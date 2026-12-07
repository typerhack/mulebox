//! One call through `mulebox-link hold`: the frames of `mulebox-link call` on the local socket
//! passed to a warm session and back, unread but for their kind. The call ends with the gateway's
//! `Exit`, and the session goes back to the pool; a `Bye` is passed on and the session dropped,
//! as is one whose caller went away mid-call (its state then is unknown). Failing to get a
//! session at all is said to the caller as an `Exit` with the code `call` would have given.

use std::sync::Arc;
use std::sync::atomic::{AtomicUsize, Ordering};

use mulebox_remote::device::{CallError, Session};
use mulebox_remote::frames::{Exit, Frame, Kind};
use tokio::net::UnixStream;

use crate::pool::Pool;

pub async fn serve(stream: UnixStream, pool: Arc<Pool>, active: Arc<AtomicUsize>) {
    active.fetch_add(1, Ordering::SeqCst);
    let _done = Done(active);
    let mut local = Session::over(stream);
    let mut taken = match pool.take().await {
        Ok(taken) => taken,
        Err((code, why, _)) => {
            let _ = local
                .send(&Frame::json(Kind::Exit, &refusal(code, &why)))
                .await;
            return;
        }
    };
    let (mut from_local, mut from_remote) = (vec![0u8; 64 * 1024], vec![0u8; 64 * 1024]);
    loop {
        tokio::select! {
            got = local.read_frame(&mut from_local) => match got {
                Ok(Some(frame)) => {
                    if taken.session.send(&frame).await.is_err() {
                        let _ = local.send(&broken("the session broke")).await;
                        return;
                    }
                }
                _ => return, // the caller went away: drop the session
            },
            got = taken.session.read_frame(&mut from_remote) => match got {
                Ok(Some(frame)) => {
                    let kind = frame.kind;
                    if local.send(&frame).await.is_err() {
                        return;
                    }
                    match kind {
                        Kind::Exit => {
                            pool.give(taken);
                            return;
                        }
                        Kind::Bye => return,
                        _ => {}
                    }
                }
                Ok(None) => {
                    let _ = local.send(&broken("the gateway closed the session")).await;
                    return;
                }
                Err(e) => {
                    let why = match e {
                        CallError::Tls(t) => format!("the inner TLS: {t}"),
                        other => other.to_string(),
                    };
                    let _ = local.send(&broken(&why)).await;
                    return;
                }
            },
        }
    }
}

/// What `call` prints for a failure, `<why> [<code>]`, as the `Exit` that makes it print it.
fn refusal(code: u8, why: &str) -> Exit {
    let (message, error) = match why.rsplit_once(" [") {
        Some((message, rest)) if rest.ends_with(']') => {
            (message.to_owned(), rest.trim_end_matches(']').to_owned())
        }
        _ => (why.to_owned(), "remote.session".to_owned()),
    };
    Exit {
        code: i32::from(code),
        error: Some(error),
        message: Some(message),
        project: None,
    }
}

fn broken(why: &str) -> Frame {
    Frame::json(
        Kind::Exit,
        &refusal(3, &format!("the session broke: {why} [remote.session]")),
    )
}

/// Counts a call as over however it ends (hold.rs stops only with none in progress).
struct Done(Arc<AtomicUsize>);

impl Drop for Done {
    fn drop(&mut self) {
        self.0.fetch_sub(1, Ordering::SeqCst);
    }
}
