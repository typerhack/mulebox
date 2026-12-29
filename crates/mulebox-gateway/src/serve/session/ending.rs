//! What a session waits for, and why it ends: the checks that hold whatever it is doing, and its goodbye.

use std::sync::Arc;
use std::time::Instant;

use mulebox_remote::SESSION_MAX;
use mulebox_remote::frames::{self, Bye, Frame, Kind};
use mulebox_remote::stream::FrameStream;
use tokio::sync::{mpsc, watch};

use super::Tls;
use crate::devices::Device;
use crate::serve::entry::Out;
use crate::serve::exec::Exec;
use crate::serve::state::Snapshot;

/// Why a session ended: quietly, or with a `Bye` to the device first.
pub(super) enum End {
    Quiet(String),
    Bye(&'static str, String),
}

pub(super) fn bye_frame(code: &str, message: &str) -> Frame {
    let said = Bye {
        error: code.to_owned(),
        message: message.to_owned(),
    };
    Frame::json(Kind::Bye, &said)
}

pub(in crate::serve) async fn bye(tls: &mut Tls, code: &str, message: &str) -> std::io::Result<()> {
    frames::write(tls, &bye_frame(code, message)).await
}

/// What one turn of a session's loop left to do.
#[derive(Clone, Copy, PartialEq)]
pub(super) enum Next {
    /// More may be read already: take the next frame.
    Frame,
    /// Nothing whole is read: wait for more bytes.
    Bytes,
    /// A frame is held back until the entry has room.
    Room,
}

/// What a session waits for, apart from the checks that go first.
pub(super) enum Ready {
    Turn,
    Read(std::io::Result<bool>),
    Out(Out),
}

/// The relay a session came by, as it was then: another address under the same id is another relay.
pub(super) struct By {
    pub id: String,
    pub url: String,
}

/// Still trusted, still given the relay it came by, and the switch that let it in on.
pub(super) fn still_allowed(device: &Device, by: &By, snap: &Snapshot) -> Result<(), End> {
    if (snap.relay(&by.id)).is_some_and(|r| r.config.url != by.url) {
        let why = "the node uses another relay now";
        return Err(End::Bye("remote.away_off", why.into()));
    }
    snap.admits(device, &by.id)
        .map_err(|e| End::Bye(e.code(), e.to_string()))
}

/// Waits until the session must end whatever it is doing: a change of the store after which the
/// device is not let in, or its day over. Safe to cancel.
pub(super) async fn over(
    snapshot: &mut watch::Receiver<Arc<Snapshot>>,
    device: &Device,
    by: &By,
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
                if let Err(end) = still_allowed(device, by, &snap) {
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
pub(super) async fn ready(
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
