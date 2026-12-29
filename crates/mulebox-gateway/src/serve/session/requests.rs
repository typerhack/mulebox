//! A session's requests: each opened after the store was read anew, answered by the entry or by the gateway
//! itself, and ended with its line in the log.

use mulebox_remote::frames::{self, Frame, Kind, Open};
use serde_json::Value;

use super::ending::{End, over, still_allowed};
use super::{GOODBYE, Session};
use crate::serve::entry::{Back, Out};
use crate::serve::exec::{Ctx, Exec, refusal};
use crate::serve::log::Line;
use crate::serve::own;
use crate::store::Store;
use crate::{allow, renewal};

impl Session {
    pub(super) async fn open(&mut self, frame: &Frame) -> Result<(), End> {
        if self.exec.is_some() {
            return Err(End::Bye(
                "remote.request_invalid",
                "a request opened before the last ended".into(),
            ));
        }
        let open: Open = frame
            .parse()
            .map_err(|e| End::Bye("remote.request_invalid", e.to_string()))?;
        // The store as it is now, not the snapshot read up to a second ago: a request on a session
        // held open (mulebox-link hold) right after a revoke or away mode off is refused.
        let fresh = self.shared.fresh().await;
        let fresh = fresh.map_err(|e| End::Quiet(format!("reading the store: {e}")))?;
        still_allowed(&self.device, &self.by, &fresh)?;
        if let Ok(now) = fresh.check(&self.device.fingerprint) {
            self.device = now.clone(); // its projects as they are now (projects.rs)
        }
        if open.op == renewal::OP && allow::op_allowed(self.device.role, &open.op, &open.args) {
            return self.renew(&open).await;
        }
        self.serial += 1;
        let ctx = Ctx {
            shared: &self.shared,
            device: &self.device,
            relay: &self.by.id,
            out: &self.out_tx,
        };
        let begun = tokio::select! {
            biased;
            end = over(&mut self.snapshot, &self.device, &self.by, self.started) => return Err(end),
            begun = Exec::start(open.clone(), self.serial, &ctx) => begun,
        };
        match begun {
            Ok(exec) => self.exec = Some(exec),
            Err(exit) => {
                let line = Line {
                    op: Some(&open.op),
                    ..Line::default()
                };
                self.log(line, "refused", &exit);
                self.send(&Frame::json(Kind::Exit, &exit)).await?;
            }
        }
        Ok(())
    }

    /// A node's certificate, answered by the gateway itself (renewal.rs).
    async fn renew(&mut self, open: &Open) -> Result<(), End> {
        let (dir, now, settings) = (
            self.shared.dir.clone(),
            self.shared.now(),
            self.shared.config.settings,
        );
        let (key, held) = (self.device.fingerprint.clone(), open.args[0].clone());
        let done = tokio::task::spawn_blocking(move || {
            Store::open(&dir).and_then(|s| renewal::renew(&s, &key, &held, now, &settings))
        })
        .await
        .map_err(|e| End::Quiet(format!("renewing a certificate: {e}")))?;
        let (exit, outcome) = match done {
            Ok(reply) => {
                self.send(&Frame::json(Kind::Data, &reply)).await?;
                (frames::Exit::default(), "done")
            }
            Err(e) => (refusal(e.code(), e.to_string()), "refused"),
        };
        let line = Line {
            op: Some(&open.op),
            ..Line::default()
        };
        self.log(line, outcome, &exit);
        self.send(&Frame::json(Kind::Exit, &exit)).await
    }

    /// A message the gateway answers itself (own.rs). Not cut short by a revoke meanwhile, which it
    /// finds under the store's lock: what it did change is always told. After a change that ends
    /// this session, its answer goes out first, as a goodbye does.
    pub(super) async fn answer(&mut self, exec: Exec, asked: &Value) -> Result<(), End> {
        let (line, ends) = match own::answer(&self.shared, &self.device, &self.by.id, asked).await {
            Ok(answered) => answered,
            Err(exit) => return self.finish(exec, exit).await,
        };
        let exit = frames::Exit::default();
        self.record(&exec, "done", Some(&exit), None);
        let said = (line.chunks(frames::MAX_FRAME))
            .map(|part| Frame::new(Kind::Data, part.to_vec()))
            .chain([Frame::json(Kind::Exit, &exit)]);
        for frame in said {
            if ends {
                let sent = tokio::time::timeout(GOODBYE, self.stream.send(&frame)).await;
                sent.map_err(|_| End::Quiet("its last answer was not taken".to_owned()))?
                    .map_err(|e| End::Quiet(format!("the connection broke: {e}")))?;
            } else {
                self.send(&frame).await?;
            }
        }
        Ok(())
    }

    pub(super) async fn deliver(&mut self, out: Out) -> Result<(), End> {
        let current = self.exec.as_ref().is_some_and(|e| e.serial == out.serial);
        if !current {
            return Ok(()); // what a request ended already still had on its way
        }
        match out.what {
            Back::Frame(frame) => self.send(&frame).await,
            Back::Done(exit) => {
                let exec = self.exec.take().expect("the current request");
                self.finish(exec, exit).await
            }
        }
    }

    pub(super) async fn finish(&mut self, exec: Exec, exit: frames::Exit) -> Result<(), End> {
        let outcome = if exit.error.is_some() && exit.code != 0 {
            "refused"
        } else {
            "done"
        };
        self.record(&exec, outcome, Some(&exit), None);
        drop(exec);
        self.send(&Frame::json(Kind::Exit, &exit)).await
    }
}
