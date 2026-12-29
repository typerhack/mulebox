//! One device's session, once accept.rs let it in: its requests one at a time (requests.rs, exec.rs). The table is checked again on every request and on every change of
//! the store: a revoked device, one whose trust ran out or that is no longer given the relay it came by, or that relay's lock shut, ends the session
//! at once, with what was running. Keys are renewed every hour (TLS `KeyUpdate`), and a session ends
//! after a day, so a full handshake follows at least daily.

use std::sync::Arc;
use std::time::{Duration, Instant};

use mulebox_remote::frames::{Frame, Kind};
use mulebox_remote::outer::Outer;
use mulebox_remote::stream::FrameStream;
use mulebox_remote::wsio::WsIo;
use tokio::io::AsyncWriteExt as _;
use tokio::sync::{mpsc, watch};
use tokio_rustls::server::TlsStream;

use super::Shared;
use super::entry::Out;
use super::exec::{Ctx, Exec, Taken};
use super::log;
use super::registry::Held;
use super::state::Snapshot;
use crate::devices::Device;
use crate::relays::Relay;
use crate::store::Store;

mod audit;
mod ending;
mod requests;

pub(super) use ending::bye;
use ending::{By, End, Next, Ready, bye_frame, over, ready, still_allowed};

/// How long the goodbye of a session that ends may take, and a write cut off by that end.
const GOODBYE: Duration = Duration::from_secs(3);

/// How often a session marks its device used, which keeps its trust from running out.
const MARK_USED: Duration = Duration::from_mins(10);

pub(super) type Tls = TlsStream<WsIo<Outer>>;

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
    by: By,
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

impl Session {
    pub(super) fn new(
        shared: Arc<Shared>,
        tls: Tls,
        device: Device,
        relay: &Relay,
        held: Held,
    ) -> Self {
        let (out_tx, out_rx) = mpsc::channel(16);
        let mut snapshot = shared.snapshot.clone();
        snapshot.mark_unchanged();
        Self {
            shared,
            stream: FrameStream::new(tls),
            device,
            by: By {
                id: relay.id.clone(),
                url: relay.config.url.clone(),
            },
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
                end = over(&mut self.snapshot, &self.device, &self.by, self.started) => return Err(end),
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
            end = over(&mut self.snapshot, &self.device, &self.by, self.started) => {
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
                still_allowed(&self.device, &self.by, &snap)?; // on every request, as it is sent
                let Some(mut exec) = self.exec.take() else {
                    return Ok(Next::Frame); // input of a request that ended already
                };
                let taken = {
                    let ctx = Ctx {
                        shared: &self.shared,
                        device: &self.device,
                        relay: &self.by.id,
                        out: &self.out_tx,
                    };
                    // It may wait on the node or the store: a revoke meanwhile ends it there.
                    tokio::select! {
                        biased;
                        end = over(&mut self.snapshot, &self.device, &self.by, self.started) => Err(end),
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
}
