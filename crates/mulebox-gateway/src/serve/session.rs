//! One device's session, once accept.rs let it in: its requests one at a time (exec.rs). The table is checked again on every request and on every change of
//! the store: a revoked device, one whose trust ran out, or away mode switched off ends the session
//! at once, with what was running. Keys are renewed every hour (TLS `KeyUpdate`), and a session ends
//! after a day, so a full handshake follows at least daily.

use std::sync::Arc;
use std::time::{Duration, Instant};

use mulebox_remote::SESSION_MAX;
use mulebox_remote::frames::{self, Bye, Frame, Kind, Open};
use mulebox_remote::outer::Outer;
use mulebox_remote::stream::FrameStream;
use mulebox_remote::wsio::WsIo;
use serde_json::Value;
use tokio::io::AsyncWriteExt as _;
use tokio::sync::{mpsc, watch};
use tokio_rustls::server::TlsStream;

use super::Shared;
use super::entry::{Back, Out};
use super::exec::{Ctx, Exec, Taken};
use super::log::{self, Line};
use super::own;
use super::registry::Held;
use super::state::Snapshot;
use crate::devices::Device;
use crate::store::Store;
use crate::{allow, renewal};

mod audit;

/// How long the goodbye of a session that ends may take, and a write cut off by that end.
const GOODBYE: Duration = Duration::from_secs(3);

/// How often a session marks its device used, which keeps its trust from running out.
const MARK_USED: Duration = Duration::from_mins(10);

pub(super) type Tls = TlsStream<WsIo<Outer>>;

/// Why a session ended: quietly, or with a `Bye` to the device first.
enum End {
    Quiet(String),
    Bye(&'static str, String),
}

fn bye_frame(code: &str, message: &str) -> Frame {
    let said = Bye {
        error: code.to_owned(),
        message: message.to_owned(),
    };
    Frame::json(Kind::Bye, &said)
}

pub(super) async fn bye(tls: &mut Tls, code: &str, message: &str) -> std::io::Result<()> {
    frames::write(tls, &bye_frame(code, message)).await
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
    stream: FrameStream<Tls>,
    device: Device,
    /// A frame of input the entry had no room for yet; nothing more is read until it has.
    held_back: Option<Frame>,
    exec: Option<Exec>,
    serial: u64,
    out_tx: mpsc::Sender<Out>,
    out_rx: mpsc::Receiver<Out>,
    snapshot: watch::Receiver<Arc<Snapshot>>,
    started: Instant,
    _held: Held,
}

/// What one turn of a session's loop left to do.
#[derive(Clone, Copy, PartialEq)]
enum Next {
    /// More may be read already: take the next frame.
    Frame,
    /// Nothing whole is read: wait for more bytes.
    Bytes,
    /// A frame is held back until the entry has room.
    Room,
}

/// What a session waits for, apart from the checks that go first.
enum Ready {
    Turn,
    Read(std::io::Result<bool>),
    Out(Out),
}

/// Still trusted, and the switch that let it in on.
fn still_allowed(device: &Device, snap: &Snapshot) -> Result<(), End> {
    snap.admits(device)
        .map_err(|e| End::Bye(e.code(), e.to_string()))
}

/// Waits until the session must end whatever it is doing: a change of the store after which the
/// device is not let in, or its day over. Safe to cancel.
async fn over(
    snapshot: &mut watch::Receiver<Arc<Snapshot>>,
    device: &Device,
    started: Instant,
) -> End {
    let day = tokio::time::sleep_until((started + SESSION_MAX).into());
    let mut day = std::pin::pin!(day);
    loop {
        tokio::select! {
            changed = snapshot.changed() => {
                if changed.is_err() {
                    return End::Quiet("the service stops".to_owned());
                }
                let snap = snapshot.borrow_and_update().clone();
                if let Err(end) = still_allowed(device, &snap) {
                    return end;
                }
            }
            () = &mut day => {
                let why = "a session lasts a day at most: connect again";
                return End::Bye("remote.session_ended", why.into());
            }
        }
    }
}

async fn room(exec: Option<&Exec>) {
    match exec.and_then(Exec::input) {
        Some(tx) => drop(tx.reserve().await),
        None => std::future::pending().await,
    }
}

/// The device's side and the entry's output, whichever is ready, neither always first. Safe to
/// cancel, as each of its waits is.
async fn ready(
    next: Next,
    stream: &mut FrameStream<Tls>,
    exec: Option<&Exec>,
    out_rx: &mut mpsc::Receiver<Out>,
) -> Ready {
    tokio::select! {
        // A yield, so that the checks and the other tasks are looked at between two frames.
        () = tokio::task::yield_now(), if next == Next::Frame => Ready::Turn,
        more = stream.fill(), if next == Next::Bytes => Ready::Read(more),
        () = room(exec), if next == Next::Room => Ready::Turn,
        Some(out) = out_rx.recv() => Ready::Out(out),
    }
}

impl Session {
    pub(super) fn new(shared: Arc<Shared>, tls: Tls, device: Device, held: Held) -> Self {
        let (out_tx, out_rx) = mpsc::channel(16);
        let mut snapshot = shared.snapshot.clone();
        snapshot.mark_unchanged();
        Self {
            shared,
            stream: FrameStream::new(tls),
            device,
            held_back: None,
            exec: None,
            serial: 0,
            out_tx,
            out_rx,
            snapshot,
            started: Instant::now(),
            _held: held,
        }
    }

    pub(super) fn device(&self) -> &Device {
        &self.device
    }

    pub(super) async fn run(&mut self) -> String {
        let ended = self.serve().await;
        // The request stops first: a goodbye may wait on a slow line.
        if let Some(mut exec) = self.exec.take() {
            exec.stop();
            self.record(&exec, "broken", None, Some("the session ended"));
        }
        let why = match ended {
            Ok(()) => "closed by the device".to_owned(),
            Err(End::Quiet(why)) => why,
            Err(End::Bye(code, message)) => {
                let bye = bye_frame(code, &message);
                let _ = tokio::time::timeout(GOODBYE, self.stream.send(&bye)).await;
                format!("{message} [{code}]")
            }
        };
        let _ = tokio::time::timeout(Duration::from_secs(2), self.stream.io_mut().shutdown()).await;
        why
    }

    async fn serve(&mut self) -> Result<(), End> {
        let (mut keys, mut used) = (Instant::now(), Instant::now());
        let mut tick = tokio::time::interval(Duration::from_secs(1));
        loop {
            // One frame a turn, and the checks before anything else that is ready: a device that
            // always has more to say, or to take, puts off neither its revoke nor the clock.
            let next = self.process().await?;
            tokio::select! {
                biased;
                end = over(&mut self.snapshot, &self.device, self.started) => return Err(end),
                _ = tick.tick() => {
                    if self.stream.silent(self.shared.config.silence).await {
                        return Err(End::Quiet(format!("nothing heard for {} s", self.shared.config.silence.as_secs())));
                    }
                    if keys.elapsed() >= mulebox_tls::KEY_REFRESH {
                        keys = Instant::now();
                        self.stream.io_mut().get_mut().1.refresh_traffic_keys()
                            .map_err(|e| End::Quiet(format!("renewing the keys: {e}")))?;
                        self.within(async |stream| stream.flush().await).await?;
                    }
                    if used.elapsed() >= MARK_USED {
                        used = Instant::now();
                        mark_used(&self.shared, &self.device.fingerprint);
                    }
                }
                ready = ready(next, &mut self.stream, self.exec.as_ref(), &mut self.out_rx) => match ready {
                    Ready::Turn => {}
                    Ready::Read(more) => {
                        if !more.map_err(|e| End::Quiet(format!("the connection broke: {e}")))? {
                            return Ok(());
                        }
                    }
                    Ready::Out(out) => self.deliver(out).await?,
                },
            }
        }
    }

    /// Writes one frame, reading beside it (stream.rs): the pings of a device busy taking a long
    /// download over a slow line are heard as they come, and keep its session. That a write
    /// ended does not: a relay that reads on takes it for a device long gone.
    async fn send(&mut self, frame: &Frame) -> Result<(), End> {
        self.within(async |stream| stream.send(frame).await).await
    }

    /// A write to the device; one that waits as long as a silence may last ends the session. So
    /// does a revoke, away mode off or the session's day being over meanwhile: the request
    /// stops at once, and the write has a moment to end, so that the goodbye can follow it.
    async fn within(
        &mut self,
        write: impl AsyncFnOnce(&mut FrameStream<Tls>) -> std::io::Result<()>,
    ) -> Result<(), End> {
        let limit = self.shared.config.silence;
        let write = tokio::time::timeout(limit, write(&mut self.stream));
        let mut write = std::pin::pin!(write);
        let written = tokio::select! {
            biased;
            end = over(&mut self.snapshot, &self.device, self.started) => {
                if let Some(exec) = &mut self.exec {
                    exec.stop();
                }
                let _ = tokio::time::timeout(GOODBYE, write).await;
                return Err(end);
            }
            written = &mut write => written,
        };
        written
            .map_err(|_| End::Quiet(format!("nothing taken for {} s", limit.as_secs())))?
            .map_err(|e| End::Quiet(format!("the connection broke: {e}")))
    }

    /// The next frame to handle: the one held back, else the next of those read.
    fn next_frame(&mut self) -> Result<Option<Frame>, End> {
        if let Some(frame) = self.held_back.take() {
            return Ok(Some(frame));
        }
        self.stream
            .next_frame()
            .map_err(|e| End::Bye("remote.request_invalid", e.to_string()))
    }

    /// Handles one frame of those read, if there is one.
    async fn process(&mut self) -> Result<Next, End> {
        let Some(frame) = self.next_frame()? else {
            return Ok(Next::Bytes);
        };
        match frame.kind {
            Kind::Ping => self.send(&Frame::new(Kind::Pong, frame.body)).await?,
            Kind::Pong => {}
            Kind::Open => self.open(&frame).await?,
            Kind::Data | Kind::End => {
                let snap = self.shared.snapshot.borrow().clone();
                still_allowed(&self.device, &snap)?; // on every request, as it is sent
                let Some(mut exec) = self.exec.take() else {
                    return Ok(Next::Frame); // input of a request that ended already
                };
                let taken = {
                    let ctx = Ctx {
                        shared: &self.shared,
                        device: &self.device,
                        out: &self.out_tx,
                    };
                    // It may wait on the node or the store: a revoke meanwhile ends it there.
                    tokio::select! {
                        biased;
                        end = over(&mut self.snapshot, &self.device, self.started) => Err(end),
                        taken = exec.take(frame, &ctx) => Ok(taken),
                    }
                };
                let taken = match taken {
                    Ok(taken) => taken,
                    Err(end) => {
                        self.exec = Some(exec); // stopped and recorded as any other then
                        return Err(end);
                    }
                };
                match taken {
                    Taken::Yes => self.exec = Some(exec),
                    Taken::Full(frame) => {
                        self.exec = Some(exec);
                        self.held_back = Some(frame);
                        return Ok(Next::Room);
                    }
                    Taken::Refused(exit) => self.finish(exec, exit).await?,
                    Taken::Own(asked) => self.answer(exec, &asked).await?,
                }
            }
            _ => {
                return Err(End::Bye(
                    "remote.request_invalid",
                    "a frame a device does not send".into(),
                ));
            }
        }
        Ok(Next::Frame)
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
        let fresh = self.shared.fresh().await;
        let fresh = fresh.map_err(|e| End::Quiet(format!("reading the store: {e}")))?;
        still_allowed(&self.device, &fresh)?;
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
        let begun = tokio::select! {
            biased;
            end = over(&mut self.snapshot, &self.device, self.started) => return Err(end),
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
            Err(e) => (super::exec::refusal(e.code(), e.to_string()), "refused"),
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
    async fn answer(&mut self, exec: Exec, asked: &Value) -> Result<(), End> {
        let (line, ends) = match own::answer(&self.shared, &self.device, asked).await {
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
}
