//! One call through `mulebox-link hold`: the frames of `mulebox-link call` on the local socket
//! passed to a warm session and back, unread but for their kind. The call ends with the gateway's
//! `Exit`, and the session goes back to the pool; a `Bye` is passed on and the session dropped,
//! as is one whose caller went away mid-call (its state then is unknown). Failing to get a
//! session at all is said to the caller as an `Exit` with the code `call` would have given.

use std::sync::Arc;
use std::sync::atomic::{AtomicUsize, Ordering};

use mulebox_remote::device::{CallError, Failed, Session};
use mulebox_remote::frames::{Exit, Frame, Kind};
use tokio::io::{AsyncRead, AsyncWrite};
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
    if pass(&mut local, &mut taken.session).await {
        pool.give(taken);
    }
}

/// Passes one call's frames both ways until it ends; whether the session can serve another.
async fn pass<L, R>(local: &mut Session<L>, remote: &mut Session<R>) -> bool
where
    L: AsyncRead + AsyncWrite + Unpin,
    R: AsyncRead + AsyncWrite + Unpin,
{
    let mut sends = true; // until a ping beside a slow caller could not be sent
    let mut failed = Failed::default();
    loop {
        tokio::select! {
            got = local.read_frame(), if !failed.any() => match got {
                Ok(Some(frame)) if frame.kind == Kind::Ping && !sends => {}
                Ok(Some(frame)) => {
                    failed.note(remote.send(&frame).await); // refused by itself once `!sends`
                }
                _ => return false, // the caller went away: drop the session
            },
            () = failed.over(), if !remote.behind() => {
                if remote.look().await {
                    continue; // it came at the last moment: why the gateway refused, perhaps
                }
                let _ = local.send(&broken("the session broke")).await;
                return false;
            }
            got = remote.read_frame() => match got {
                Ok(Some(frame)) => {
                    let kind = frame.kind;
                    // The caller may wait on a slow reader of its own (a paused pager): its
                    // pings do not get past this write, so the gateway is pinged from here.
                    let taking = tokio::time::Instant::now();
                    let (taken, pinged) = remote.beside(local.send_unhurried(&frame)).await;
                    if taken.is_err() {
                        return false;
                    }
                    sends &= pinged;
                    failed.leave_out(taking);
                    match kind {
                        Kind::Exit => return sends && !failed.any(),
                        Kind::Bye => return false,
                        _ => {}
                    }
                }
                Ok(None) => {
                    let _ = local.send(&broken("the gateway closed the session")).await;
                    return false;
                }
                Err(e) => {
                    let why = match e {
                        CallError::Tls(t) => format!("the inner TLS: {t}"),
                        other => other.to_string(),
                    };
                    let _ = local.send(&broken(&why)).await;
                    return false;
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

#[cfg(test)]
mod tests {
    use mulebox_remote::device::Session;
    use mulebox_remote::frames::{self, Exit, Frame, Kind, MAX_FRAME};
    use mulebox_remote::{HEARTBEAT, SILENCE};
    use tokio::io::{duplex, split};
    use tokio::time::timeout;

    #[tokio::test(start_paused = true)]
    async fn a_caller_that_takes_nothing_for_a_while_keeps_its_session() {
        let (local, mut caller) = duplex(1024);
        let (remote, gateway) = duplex(1 << 16);
        let passing = tokio::spawn(async move {
            super::pass(&mut Session::over(local), &mut Session::over(remote)).await
        });
        let (mut from, mut to) = split(gateway);
        let part = Frame::new(Kind::Data, vec![b'l'; MAX_FRAME]);
        frames::write(&mut to, &part).await.unwrap();
        for _ in 0..12 {
            let ping = timeout(SILENCE, frames::read(&mut from)).await;
            let ping = ping.expect("no ping for a silence").unwrap();
            assert_eq!(ping.expect("the session dropped").kind, Kind::Ping);
        }
        frames::write(&mut to, &Frame::json(Kind::Exit, &Exit::default()))
            .await
            .unwrap();
        assert_eq!(frames::read(&mut caller).await.unwrap(), Some(part));
        let exit = frames::read(&mut caller).await.unwrap().unwrap();
        assert_eq!(exit.kind, Kind::Exit);
        assert!(passing.await.unwrap(), "the session serves the next call");
    }

    #[tokio::test(start_paused = true)]
    async fn a_refusal_read_beside_a_failed_write_reaches_the_caller() {
        for gone in [true, false] {
            let (local, mut caller) = duplex(1 << 20);
            let (remote, mut gateway) = duplex(1024);
            let passing = tokio::spawn(async move {
                super::pass(&mut Session::over(local), &mut Session::over(remote)).await
            });
            let part = Frame::new(Kind::Data, vec![1; MAX_FRAME]);
            frames::write(&mut caller, &part).await.unwrap();
            tokio::time::sleep(HEARTBEAT).await; // its write waits by now
            let bye = Frame::new(Kind::Bye, b"{}".to_vec());
            frames::write(&mut gateway, &bye).await.unwrap();
            let gateway = (!gone).then_some(gateway);
            assert_eq!(frames::read(&mut caller).await.unwrap(), Some(bye));
            assert!(!passing.await.unwrap());
            drop(gateway);
        }
    }

    #[tokio::test(start_paused = true)]
    async fn a_slow_caller_does_not_use_up_the_time_for_a_refusal() {
        for round in 0..20 {
            let (local, caller) = duplex(1024);
            let (remote, mut gateway) = duplex(1024);
            let passing = tokio::spawn(async move {
                super::pass(&mut Session::over(local), &mut Session::over(remote)).await
            });
            let (mut from, mut to) = split(caller);
            let upload = Frame::new(Kind::Data, vec![1; 2000]);
            frames::write(&mut to, &upload).await.unwrap();
            for _ in 0..2 {
                let output = Frame::new(Kind::Data, vec![2; 900]);
                frames::write(&mut gateway, &output).await.unwrap();
            }
            // Its write waits out its minute, then the second output waits on the caller.
            tokio::time::sleep(SILENCE + HEARTBEAT / 2).await;
            let bye = Frame::new(Kind::Bye, b"{}".to_vec());
            frames::write(&mut gateway, &bye).await.unwrap();
            for _ in 0..2 {
                let output = frames::read(&mut from).await.unwrap().unwrap();
                assert_eq!(output.kind, Kind::Data);
            }
            let last = frames::read(&mut from).await.unwrap();
            assert_eq!(last, Some(bye), "round {round}");
            assert!(!passing.await.unwrap());
        }
    }

    #[tokio::test(start_paused = true)]
    async fn a_caller_gone_while_it_took_nothing_drops_the_session() {
        let (local, caller) = duplex(1024);
        let (remote, mut gateway) = duplex(1 << 20);
        let passing = tokio::spawn(async move {
            super::pass(&mut Session::over(local), &mut Session::over(remote)).await
        });
        frames::write(&mut gateway, &Frame::new(Kind::Data, vec![1; 10_000]))
            .await
            .unwrap();
        tokio::time::sleep(HEARTBEAT * 5).await;
        assert!(!passing.is_finished());
        drop(caller);
        assert!(!timeout(HEARTBEAT, passing).await.unwrap().unwrap());
    }
}
