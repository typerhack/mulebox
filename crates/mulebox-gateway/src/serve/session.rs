//! One device's session, once accept.rs let it in: its requests one at a time (exec.rs). The table is checked again on every request and on every change of
//! the store: a revoked device, one whose trust ran out, or away mode switched off ends the session
//! at once, with what was running. Keys are renewed every hour (TLS `KeyUpdate`), and a session ends
//! after a day, so a full handshake follows at least daily.

use std::collections::VecDeque;
use std::sync::Arc;
use std::time::{Duration, Instant};

use mulebox_remote::frames::{self, Bye, Decoder, Frame, Kind, Open};
use mulebox_remote::outer::Outer;
use mulebox_remote::wsio::WsIo;
use mulebox_remote::{SESSION_MAX, SILENCE};
use tokio::io::{AsyncReadExt as _, AsyncWriteExt as _};
use tokio::sync::mpsc;
use tokio_rustls::server::TlsStream;

use super::Shared;
use super::entry::{Back, Out};
use super::exec::{Ctx, Exec, Taken};
use super::log::{self, Line};
use super::registry::Held;
use super::state::Snapshot;
use crate::devices::Device;
use crate::store::Store;
use crate::{allow, renewal};

/// How often a session marks its device used, which keeps its trust from running out.
const MARK_USED: Duration = Duration::from_mins(10);

pub(super) type Tls = TlsStream<WsIo<Outer>>;

/// Why a session ended: quietly, or with a `Bye` to the device first.
enum End {
    Quiet(String),
    Bye(&'static str, String),
}

pub(super) async fn bye(tls: &mut Tls, code: &str, message: &str) -> std::io::Result<()> {
    let said = Bye {
        error: code.to_owned(),
        message: message.to_owned(),
    };
    frames::write(tls, &Frame::json(Kind::Bye, &said)).await
}

/// Marks the device used, which keeps its trust (devices.rs, `admit`), under the store's lock.
pub(super) fn mark_used(shared: &Arc<Shared>, fingerprint: &str) {
    let (dir, fp, now, settings) = (
        shared.dir.clone(),
        fingerprint.to_owned(),
        shared.now(),
        shared.config.settings,
    );
    tokio::task::spawn_blocking(move || {
        let done = Store::open(&dir).and_then(|store| {
            let mut table: crate::devices::Devices =
                store.read_json(crate::devices::FILE)?.unwrap_or_default();
            table.admit(&fp, now, &settings)?;
            store.write_json(crate::devices::FILE, &table)
        });
        if let Err(e) = done {
            log::say(&format!("could not mark a device used: {e}"));
        }
    });
}

pub(super) struct Session {
    shared: Arc<Shared>,
    tls: Tls,
    device: Device,
    decoder: Decoder,
    inbox: VecDeque<Frame>,
    exec: Option<Exec>,
    serial: u64,
    out_tx: mpsc::Sender<Out>,
    out_rx: mpsc::Receiver<Out>,
    heard: Instant,
    _held: Held,
}

async fn room(exec: Option<&Exec>) {
    match exec.and_then(Exec::input) {
        Some(tx) => drop(tx.reserve().await),
        None => std::future::pending().await,
    }
}

impl Session {
    pub(super) fn new(shared: Arc<Shared>, tls: Tls, device: Device, held: Held) -> Self {
        let (out_tx, out_rx) = mpsc::channel(16);
        Self {
            shared,
            tls,
            device,
            decoder: Decoder::default(),
            inbox: VecDeque::new(),
            exec: None,
            serial: 0,
            out_tx,
            out_rx,
            heard: Instant::now(),
            _held: held,
        }
    }

    pub(super) fn device(&self) -> &Device {
        &self.device
    }

    pub(super) async fn run(&mut self) -> String {
        let why = match self.serve().await {
            Ok(()) => "closed by the device".to_owned(),
            Err(End::Quiet(why)) => why,
            Err(End::Bye(code, message)) => {
                let _ = bye(&mut self.tls, code, &message).await;
                format!("{message} [{code}]")
            }
        };
        if let Some(exec) = self.exec.take() {
            self.record(&exec, "broken", None, Some("the session ended"));
        }
        let _ = tokio::time::timeout(Duration::from_secs(2), self.tls.shutdown()).await;
        why
    }

    async fn serve(&mut self) -> Result<(), End> {
        let mut snapshot = self.shared.snapshot.clone();
        snapshot.mark_unchanged();
        let (started, mut keys, mut used) = (Instant::now(), Instant::now(), Instant::now());
        let mut tick = tokio::time::interval(Duration::from_secs(1));
        let mut buf = vec![0u8; 64 * 1024];
        loop {
            self.process().await?;
            let waiting = !self.inbox.is_empty();
            tokio::select! {
                n = self.tls.read(&mut buf), if !waiting => {
                    let n = n.map_err(|e| End::Quiet(format!("the connection broke: {e}")))?;
                    if n == 0 {
                        return Ok(());
                    }
                    self.heard = Instant::now();
                    self.decoder.push(&buf[..n]);
                    while let Some(frame) = self.decoder.next_frame().map_err(|e| {
                        End::Bye("remote.request_invalid", e.to_string())
                    })? {
                        self.inbox.push_back(frame);
                    }
                }
                () = room(self.exec.as_ref()), if waiting => {}
                Some(out) = self.out_rx.recv() => self.deliver(out).await?,
                r = snapshot.changed() => {
                    r.map_err(|_| End::Quiet("the service stops".to_owned()))?;
                    let snap = snapshot.borrow_and_update().clone();
                    self.still_allowed(&snap)?;
                }
                _ = tick.tick() => {
                    if self.heard.elapsed() > SILENCE {
                        return Err(End::Quiet(format!("nothing heard for {} s", SILENCE.as_secs())));
                    }
                    if started.elapsed() > SESSION_MAX {
                        return Err(End::Bye("remote.session_ended", "a session lasts a day at most: connect again".into()));
                    }
                    if keys.elapsed() >= mulebox_tls::KEY_REFRESH {
                        keys = Instant::now();
                        self.tls.get_mut().1.refresh_traffic_keys()
                            .map_err(|e| End::Quiet(format!("renewing the keys: {e}")))?;
                        self.tls.flush().await.map_err(|e| End::Quiet(e.to_string()))?;
                    }
                    if used.elapsed() >= MARK_USED {
                        used = Instant::now();
                        mark_used(&self.shared, &self.device.fingerprint);
                    }
                }
            }
        }
    }

    /// Checked on every change of the store: still trusted, and the switch that let it in on.
    fn still_allowed(&self, snap: &Snapshot) -> Result<(), End> {
        if let Err(e) = snap.check(&self.device.fingerprint) {
            return Err(End::Bye(e.code(), e.to_string()));
        }
        snap.lets_in(self.device.role)
            .map_err(|e| End::Bye(e.code(), e.to_string()))
    }

    /// Writes one frame. A write that ends means the device is taking what is sent (the relay
    /// reads from here only as fast as it writes to the device), so it counts as hearing from
    /// it: a long download over a slow link keeps its session, though the loop reads less
    /// often while it writes. A write that waits for SILENCE ends the session.
    async fn send(&mut self, frame: &Frame) -> Result<(), End> {
        tokio::time::timeout(SILENCE, frames::write(&mut self.tls, frame))
            .await
            .map_err(|_| End::Quiet(format!("nothing taken for {} s", SILENCE.as_secs())))?
            .map_err(|e| End::Quiet(format!("the connection broke: {e}")))?;
        self.heard = Instant::now();
        Ok(())
    }

    /// Handles the frames read, until one must wait for the entry to have room.
    async fn process(&mut self) -> Result<(), End> {
        while let Some(frame) = self.inbox.pop_front() {
            match frame.kind {
                Kind::Ping => self.send(&Frame::new(Kind::Pong, frame.body)).await?,
                Kind::Pong => {}
                Kind::Open => self.open(&frame).await?,
                Kind::Data | Kind::End => {
                    let snap = self.shared.snapshot.borrow().clone();
                    self.still_allowed(&snap)?; // on every request, as it is sent
                    let Some(mut exec) = self.exec.take() else {
                        continue; // input of a request that ended already
                    };
                    let taken = {
                        let ctx = Ctx {
                            shared: &self.shared,
                            device: &self.device,
                            out: &self.out_tx,
                        };
                        exec.take(frame, &ctx).await
                    };
                    match taken {
                        Taken::Yes => self.exec = Some(exec),
                        Taken::Full(frame) => {
                            self.exec = Some(exec);
                            self.inbox.push_front(frame);
                            return Ok(());
                        }
                        Taken::Refused(exit) => self.finish(exec, exit).await?,
                    }
                }
                _ => {
                    return Err(End::Bye(
                        "remote.request_invalid",
                        "a frame a device does not send".into(),
                    ));
                }
            }
        }
        Ok(())
    }

    async fn open(&mut self, frame: &Frame) -> Result<(), End> {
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
        let (dir, now, settings) = (
            self.shared.dir.clone(),
            self.shared.now(),
            self.shared.config.settings,
        );
        let fresh = tokio::task::spawn_blocking(move || Snapshot::load(&dir, now, &settings))
            .await
            .map_err(|e| End::Quiet(format!("reading the store: {e}")))?;
        self.still_allowed(&fresh)?;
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
            out: &self.out_tx,
        };
        match Exec::start(open.clone(), self.serial, &ctx).await {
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
            Err(e) => (super::exec::refusal(e.code(), e.to_string()), "refused"),
        };
        let line = Line {
            op: Some(&open.op),
            ..Line::default()
        };
        self.log(line, outcome, &exit);
        self.send(&Frame::json(Kind::Exit, &exit)).await
    }

    async fn deliver(&mut self, out: Out) -> Result<(), End> {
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

    async fn finish(&mut self, exec: Exec, exit: frames::Exit) -> Result<(), End> {
        let outcome = if exit.error.is_some() && exit.code != 0 {
            "refused"
        } else {
            "done"
        };
        self.record(&exec, outcome, Some(&exit), None);
        drop(exec);
        self.send(&Frame::json(Kind::Exit, &exit)).await
    }

    fn record<'a>(
        &'a self,
        exec: &'a Exec,
        outcome: &'a str,
        exit: Option<&'a frames::Exit>,
        why: Option<&'a str>,
    ) {
        let mut line = Line {
            op: Some(&exec.open.op),
            message: exec.message.as_deref(),
            project: exit
                .and_then(|e| e.project.as_deref())
                .or(exec.project.as_deref()),
            digest: exec.digest(),
            error: why,
            ..Line::default()
        };
        if let Some(exit) = exit {
            self.log(line, outcome, exit);
        } else {
            line.outcome = Some(outcome);
            self.write(line);
        }
    }

    fn log<'a>(&'a self, mut line: Line<'a>, outcome: &'a str, exit: &'a frames::Exit) {
        line.outcome = Some(outcome);
        line.exit = Some(exit.code);
        line.error = line.error.or(exit.error.as_deref());
        self.write(line);
    }

    fn write<'a>(&'a self, mut line: Line<'a>) {
        line.at = self.shared.now();
        line.event = "request";
        line.device = Some(&self.device.name);
        log::write(&self.shared.dir, &line);
    }
}
