//! The coordinator's remote entry (`coordinator/remote_entry.py`): a Unix socket of the node's user
//! that only the gateway's group may open. One connection per request, in the frames of
//! mulebox-remote/1: `Open` with the device's identity added (its name, key and projects, as the
//! gateway's table has them, never as the device said), then its input; back come its output and
//! `Exit`. The gateway needs no shell and no key of the node's user for this.

use std::path::Path;

use mulebox_remote::frames::{self, Exit, Frame, Kind, Open};
use serde::Serialize;
use tokio::net::UnixStream;
use tokio::net::unix::{OwnedReadHalf, OwnedWriteHalf};
use tokio::sync::mpsc;
use tokio::task::JoinHandle;

use crate::devices::{Device, Role};

/// The version of what the gateway tells the entry, beside the frames.
pub const VERSION: u32 = 1;
/// The version a node's requests carry: an entry from before nodes in other places reads version 1
/// alone and refuses it, where it would else take the node for a device.
pub const NODE_VERSION: u32 = 2;

/// What goes from a request's session to the entry.
pub enum ToEntry {
    Data(Vec<u8>),
    End,
}

/// What comes back to the session of request `serial`.
pub struct Out {
    pub serial: u64,
    pub what: Back,
}

pub enum Back {
    Frame(Frame),
    Done(Exit),
}

#[derive(Serialize)]
struct Header<'a> {
    v: u32,
    op: &'a str,
    args: &'a [String],
    role: &'a str,
    device: &'a str,
    fingerprint: &'a str,
    projects: &'a [String],
    /// The projects whose compose jobs it may send, walled (M27.8).
    compose_projects: &'a [String],
    queued_jobs: u32,
    /// What this gateway can, so that the node names a way from away only where there is one.
    features: &'a [&'a str],
}

/// Opens a request at the entry, as `device`.
///
/// # Errors
/// When the entry does not answer (the coordinator's service is down, or remote access is not set
/// up on the node).
pub async fn open(
    path: &Path,
    open: &Open,
    device: &Device,
    queued_jobs: u32,
) -> std::io::Result<(OwnedReadHalf, OwnedWriteHalf)> {
    let mut stream = UnixStream::connect(path).await?;
    let header = Header {
        v: match device.role {
            Role::Device => VERSION,
            Role::Node => NODE_VERSION,
        },
        role: device.role.name(),
        op: &open.op,
        args: &open.args,
        device: &device.name,
        fingerprint: &device.fingerprint,
        projects: &device.projects,
        compose_projects: &device.compose,
        queued_jobs,
        features: &[crate::remote_page::FEATURE, crate::permission::FEATURE],
    };
    frames::write(&mut stream, &Frame::json(Kind::Open, &header)).await?;
    Ok(stream.into_split())
}

/// The refusal a request gets when the entry is not there or went away.
#[must_use]
pub fn down(why: &str) -> Exit {
    Exit {
        code: 4,
        error: Some("remote.entry_down".into()),
        message: Some(format!("the coordinator's remote entry: {why}")),
        project: None,
    }
}

/// Passes the entry's output back until its `Exit`; an entry that goes away first ends the
/// request as `remote.entry_down`.
pub fn read_back(mut from: OwnedReadHalf, to: mpsc::Sender<Out>, serial: u64) -> JoinHandle<()> {
    tokio::spawn(async move {
        let what = loop {
            match frames::read(&mut from).await {
                Ok(Some(frame)) if frame.kind == Kind::Exit => {
                    break Back::Done(frame.parse().unwrap_or_else(|e| down(&e.to_string())));
                }
                Ok(Some(frame)) if matches!(frame.kind, Kind::Data | Kind::Err) => {
                    if to
                        .send(Out {
                            serial,
                            what: Back::Frame(frame),
                        })
                        .await
                        .is_err()
                    {
                        return;
                    }
                }
                Ok(Some(_)) => break Back::Done(down("it sent a frame it may not")),
                Ok(None) => break Back::Done(down("it ended without an exit")),
                Err(e) => break Back::Done(down(&e.to_string())),
            }
        };
        let _ = to.send(Out { serial, what }).await;
    })
}

/// Passes the device's input to the entry.
pub fn write_on(mut to: OwnedWriteHalf, mut from: mpsc::Receiver<ToEntry>) -> JoinHandle<()> {
    tokio::spawn(async move {
        while let Some(next) = from.recv().await {
            // An `rpc` line comes whole, once its type was read, and may be over one frame.
            let sent = match next {
                ToEntry::Data(bytes) => frames::write_data(&mut to, &bytes).await,
                ToEntry::End => frames::write(&mut to, &Frame::new(Kind::End, Vec::new())).await,
            };
            if sent.is_err() {
                return;
            }
        }
    })
}
