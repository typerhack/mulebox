//! One request of a session: the gateway's own check first (allow.rs: the stream, its words, and
//! for `rpc` the message's type, read off its first line before anything reaches the node), then
//! the device's counts (registry.rs: uploads and live views at once, an upload's bytes), then the
//! request passed to the remote entry (entry.rs), its input under backpressure. A submit of a
//! project not on the device's list is refused, or with one code added to it (projects.rs); an
//! upgrade to a release is confirmed with its code first (upgrade.rs). What the gateway answers
//! itself is given back to the session, and never reaches the entry (own.rs).

use std::sync::Arc;

use mulebox_remote::frames::{Exit, Frame, Kind, Open};
use serde_json::Value;
use tokio::sync::mpsc::{self, error::TrySendError};
use tokio::task::JoinHandle;

use super::Shared;
use super::entry::{self, Out, ToEntry};
use super::registry::{Count, Held};
use super::state::Snapshot;
use crate::allow;
use crate::devices::Device;
use crate::store::Store;

/// The longest first line of an `rpc` request, as the node reads it (common/protocol.py).
pub const MAX_LINE: usize = 1 << 20;

pub struct Ctx<'a> {
    pub shared: &'a Arc<Shared>,
    pub device: &'a Device,
    /// The relay its session came by.
    pub relay: &'a str,
    pub out: &'a mpsc::Sender<Out>,
}

/// What became of a frame of input.
pub enum Taken {
    Yes,
    /// The entry has no room yet: the same frame, to give again.
    Full(Frame),
    Refused(Exit),
    /// A message the gateway answers itself (allow.rs, `GATEWAY_MESSAGES`), its whole line.
    Own(Value),
}

pub struct Exec {
    pub serial: u64,
    pub open: Open,
    pub message: Option<String>,
    pub project: Option<String>,
    sniff: Option<Vec<u8>>,
    to_entry: Option<mpsc::Sender<ToEntry>>,
    tasks: Vec<JoinHandle<()>>,
    guards: Vec<Held>,
    sent: u64,
    upload_limit: Option<u64>,
    /// A submit's project not on the device's list, with the code that adds it, if one came.
    add: Option<(String, Option<String>)>,
    /// The device's projects once one was added, for the entry.
    projects: Option<Vec<String>>,
    /// An upgrade to a release, to confirm before it goes on (upgrade.rs).
    upgrade: Option<super::upgrade::Asked>,
    own: Option<Value>,
}

/// A refusal with its code, as `mulebox rpc` would end one: exit 4.
#[must_use]
pub fn refusal(code: &str, message: impl Into<String>) -> Exit {
    Exit {
        code: 4,
        error: Some(code.to_owned()),
        message: Some(message.into()),
        project: None,
    }
}

impl Exec {
    /// Checks `open` and begins it.
    ///
    /// # Errors
    /// The refusal to send back: a stream not open from away, a limit reached, the entry down.
    pub async fn start(open: Open, serial: u64, ctx: &Ctx<'_>) -> Result<Self, Exit> {
        if !allow::op_allowed(ctx.device.role, &open.op, &open.args) {
            return Err(refusal(
                "remote.not_allowed",
                format!("`{}` with those words is not open from away", open.op),
            ));
        }
        let limits = ctx.shared.snapshot.borrow().limits;
        let mut exec = Self {
            serial,
            message: None,
            project: None,
            sniff: None,
            to_entry: None,
            tasks: Vec::new(),
            guards: Vec::new(),
            sent: 0,
            upload_limit: None,
            add: None,
            projects: None,
            upgrade: None,
            own: None,
            open,
        };
        if allow::UPLOADS.contains(&exec.open.op.as_str()) {
            exec.hold(ctx, Count::Upload, limits.uploads, "uploads")?;
            exec.upload_limit = Some(limits.upload_bytes);
        }
        // An upload that resumes comes in several streams, each under the limit: the whole it
        // names is held to it here (the node refuses more than it named).
        if let Some((_, at)) = allow::RESUMES.iter().find(|(op, _)| *op == exec.open.op) {
            let named = exec.open.args.get(*at).and_then(|w| w.parse::<u64>().ok());
            if named.is_none_or(|n| n > limits.upload_bytes) {
                return Err(refusal(
                    "remote.limit",
                    format!(
                        "an upload from away sends {} bytes at most",
                        limits.upload_bytes
                    ),
                ));
            }
        }
        if exec.open.op == "rpc" {
            exec.sniff = Some(Vec::new());
        } else {
            exec.connect(ctx, Vec::new()).await?;
        }
        Ok(exec)
    }

    /// Ends it now: the entry's connection closes, and what it counted is given back.
    pub fn stop(&mut self) {
        for task in self.tasks.drain(..) {
            task.abort();
        }
        self.to_entry = None;
        self.guards.clear();
    }

    fn hold(&mut self, ctx: &Ctx<'_>, count: Count, limit: u32, what: &str) -> Result<(), Exit> {
        let now = ctx.shared.now();
        let held = ctx
            .shared
            .registry
            .take(count, &ctx.device.name, limit, now)
            .ok_or_else(|| {
                refusal(
                    "remote.limit",
                    format!("{} has {limit} {what} at once already", ctx.device.name),
                )
            })?;
        self.guards.push(held);
        Ok(())
    }

    /// The snapshot's digest an upload names, for the requests log.
    #[must_use]
    pub fn digest(&self) -> Option<&str> {
        allow::UPLOADS
            .contains(&self.open.op.as_str())
            .then(|| self.open.args.get(1).map(String::as_str))
            .flatten()
    }

    /// The entry's input, to wait on when it has no room.
    #[must_use]
    pub fn input(&self) -> Option<&mpsc::Sender<ToEntry>> {
        self.to_entry.as_ref()
    }

    async fn connect(&mut self, ctx: &Ctx<'_>, first: Vec<u8>) -> Result<(), Exit> {
        let queued = ctx.shared.snapshot.borrow().limits.queued_jobs;
        let device = self.projects.as_ref().map(|projects| Device {
            projects: projects.clone(),
            ..ctx.device.clone()
        });
        let device = device.as_ref().unwrap_or(ctx.device);
        let (from, to) = entry::open(&ctx.shared.config.entry, &self.open, device, queued)
            .await
            .map_err(|e| entry::down(&e.to_string()))?;
        if !first.is_empty() {
            // What came before may have waited (a code, the node's answer), and this starts it.
            let fresh = ctx.shared.fresh().await;
            let fresh = fresh.map_err(|e| refusal("remote.internal", e.to_string()))?;
            let admitted = fresh.admits(ctx.device, ctx.relay);
            admitted.map_err(|e| refusal(e.code(), e.to_string()))?;
        }
        let (tx, rx) = mpsc::channel(16);
        self.tasks
            .push(entry::read_back(from, ctx.out.clone(), self.serial));
        self.tasks.push(entry::write_on(to, rx));
        if !first.is_empty() {
            let _ = tx.send(ToEntry::Data(first)).await; // a new channel has room
        }
        self.to_entry = Some(tx);
        Ok(())
    }

    /// Takes a frame of the device's input (`Data` or `End`).
    pub async fn take(&mut self, frame: Frame, ctx: &Ctx<'_>) -> Taken {
        if let Some(sniff) = self.sniff.as_mut() {
            let end = frame.kind == Kind::End;
            sniff.extend_from_slice(&frame.body);
            let Some(cut) = sniff
                .iter()
                .position(|b| *b == b'\n')
                .or(end.then_some(sniff.len()))
            else {
                if sniff.len() > MAX_LINE {
                    return Taken::Refused(refusal(
                        "remote.request_invalid",
                        "the request's line is over 1 MiB",
                    ));
                }
                return Taken::Yes;
            };
            let (line, rest) = (sniff[..cut].to_vec(), sniff[cut..].to_vec());
            let first = match self.first_line(&line, &rest, ctx) {
                Ok(Some(clean)) => [clean, rest].concat(),
                Ok(None) => self.sniff.take().unwrap_or_default(),
                Err(exit) => return Taken::Refused(exit),
            };
            self.sniff = None;
            if let Some(asked) = self.own.take() {
                return Taken::Own(asked);
            }
            if let Err(exit) = self.add_project(ctx).await {
                return Taken::Refused(exit);
            }
            if let Some(asked) = self.upgrade.take()
                && let Err(exit) = super::upgrade::confirm(asked, ctx).await
            {
                return Taken::Refused(exit);
            }
            if let Err(exit) = self.connect(ctx, first).await {
                return Taken::Refused(exit);
            }
            if end && let Some(tx) = &self.to_entry {
                let _ = tx.send(ToEntry::End).await;
            }
            return Taken::Yes;
        }
        let Some(tx) = &self.to_entry else {
            return Taken::Yes;
        };
        let size = frame.body.len() as u64;
        if let Some(limit) = self.upload_limit
            && self.sent + size > limit
        {
            return Taken::Refused(refusal(
                "remote.limit",
                format!("an upload from away sends {limit} bytes at most"),
            ));
        }
        let item = if frame.kind == Kind::End {
            ToEntry::End
        } else {
            ToEntry::Data(frame.body)
        };
        match tx.try_send(item) {
            Ok(()) | Err(TrySendError::Closed(_)) => {
                self.sent += size;
                Taken::Yes
            }
            Err(TrySendError::Full(ToEntry::Data(body))) => {
                Taken::Full(Frame::new(Kind::Data, body))
            }
            Err(TrySendError::Full(ToEntry::End)) => Taken::Full(Frame::new(Kind::End, Vec::new())),
        }
    }

    /// The message an `rpc` request sends, checked by its type; the line to pass on in its place
    /// when it carried a code, which never reaches the node.
    fn first_line(
        &mut self,
        line: &[u8],
        rest: &[u8],
        ctx: &Ctx<'_>,
    ) -> Result<Option<Vec<u8>>, Exit> {
        let mut parsed: Value = serde_json::from_slice(line).map_err(|_| {
            refusal(
                "remote.request_invalid",
                "the request is not a mulebox message",
            )
        })?;
        let kind = parsed["type"].as_str().unwrap_or_default().to_owned();
        if allow::answered_here(ctx.device.role, &kind) {
            self.message = Some(kind);
            super::own::whole(line, rest)?;
            if crate::remote_page::screen(&parsed["body"]).is_ok() {
                self.project = parsed["body"]["project"].as_str().map(str::to_owned);
            }
            self.own = Some(parsed);
            return Ok(None);
        }
        if !allow::message_allowed(ctx.device.role, &kind) {
            return Err(refusal(
                "remote.not_allowed",
                format!(
                    "`{kind}` is for the LAN only: a {} from away may not send it",
                    ctx.device.role.name()
                ),
            ));
        }
        if kind == "board" {
            let action = parsed["body"]["action"].as_str().unwrap_or_default();
            if !allow::BOARD_ACTIONS.contains(&action) {
                return Err(refusal(
                    "remote.not_allowed",
                    format!("`board` with action `{action}` is not open from away"),
                ));
            }
        }
        let action = parsed["body"]["action"].as_str().unwrap_or_default();
        if kind == "permission" && !allow::PERMISSION_ACTIONS.contains(&action) {
            return Err(refusal(
                "remote.not_allowed",
                format!("`permission` with action `{action}` is not open from away"),
            ));
        }
        let streams = matches!(kind.as_str(), "watch" | "queue_watch")
            || (kind == "permission" && action == "wait")
            || (kind == "board"
                && matches!(parsed["body"]["action"].as_str(), Some("live" | "log")));
        if streams {
            let limit = ctx.shared.snapshot.borrow().limits.watches;
            self.hold(ctx, Count::Watch, limit, "live views")?;
        }
        if kind == "upgrade" {
            self.upgrade = super::upgrade::screen(&mut parsed)?;
            self.message = Some(kind);
            return Ok(Some(serde_json::to_vec(&parsed).unwrap_or_default()));
        }
        self.project = parsed["body"]["project"].as_str().map(str::to_owned);
        let code = parsed["body"]
            .as_object_mut()
            .and_then(|b| b.remove("project_code"));
        if kind == "submit"
            && let Some(project) = &self.project
            && !ctx.device.projects.contains(project)
        {
            let code = code.as_ref().and_then(Value::as_str).map(str::to_owned);
            self.add = Some((project.clone(), code));
        }
        self.message = Some(kind);
        Ok(code.map(|_| serde_json::to_vec(&parsed).unwrap_or_default()))
    }

    /// A submit's project put on the device's list with its code, or the refusal: no code
    /// (`remote.code_needed`), a wrong one, a lock-out.
    async fn add_project(&mut self, ctx: &Ctx<'_>) -> Result<(), Exit> {
        let Some((project, code)) = self.add.take() else {
            return Ok(());
        };
        let (dir, device) = (ctx.shared.dir.clone(), ctx.device.clone());
        let relay = ctx.relay.to_owned();
        let (now, settings) = (ctx.shared.now(), ctx.shared.config.settings);
        let added = tokio::task::spawn_blocking(move || {
            let store = Store::open(&dir)?;
            Snapshot::load(&dir, now, &settings).admits(&device, &relay)?;
            crate::projects::add_from_away(
                &store,
                &device.fingerprint,
                &project,
                code.as_deref(),
                now,
                &settings,
            )
        })
        .await
        .map_err(|e| refusal("remote.internal", e.to_string()))?;
        match added {
            Ok(list) => {
                self.projects = Some(list);
                Ok(())
            }
            Err(e) => Err(refusal(e.code(), e.to_string())),
        }
    }
}

impl Drop for Exec {
    fn drop(&mut self) {
        self.stop();
    }
}
