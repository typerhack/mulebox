//! A device whose own output waits on a slow reader (a paused pager) is still there, and says so.

use std::time::Duration;

use mulebox_remote::device::{CallError, Session};
use mulebox_remote::frames::{self, Bye, Exit, Frame, Kind, MAX_FRAME, Open};
use mulebox_remote::{HEARTBEAT, SILENCE};
use tokio::io::{AsyncReadExt as _, DuplexStream, ReadHalf, duplex, empty, sink, split};
use tokio::time::{sleep, timeout};

fn open() -> Open {
    Open {
        op: "rpc".into(),
        args: vec![],
    }
}

/// Reads up to the next ping, which must come before the gateway would take it for silent.
async fn next_ping(far: &mut ReadHalf<DuplexStream>) {
    let ping = async { while frames::read(far).await.unwrap().unwrap().kind != Kind::Ping {} };
    timeout(SILENCE, ping).await.expect("no ping for a silence");
}

#[tokio::test(start_paused = true)]
async fn a_paused_reader_does_not_stop_the_pings_nor_lose_output() {
    let (near, far) = duplex(1 << 16);
    let (out, mut pager) = duplex(16);
    let call = tokio::spawn(async move {
        Session::over(near)
            .call(&open(), empty(), out, sink())
            .await
    });
    let (mut from, mut to) = split(far);
    // More than the link reads ahead, so that it stops taking it.
    let sender = tokio::spawn(async move {
        for _ in 0..4 {
            let part = Frame::new(Kind::Data, vec![b'l'; MAX_FRAME]);
            frames::write(&mut to, &part).await.unwrap();
        }
        frames::write(&mut to, &Frame::json(Kind::Exit, &Exit::default()))
            .await
            .unwrap();
        to
    });
    for _ in 0..12 {
        next_ping(&mut from).await; // several silences long
    }
    assert!(!sender.is_finished(), "read without bound");
    tokio::spawn(async move { while frames::read(&mut from).await.is_ok_and(|f| f.is_some()) {} });
    let mut all = Vec::new();
    pager.read_to_end(&mut all).await.unwrap();
    assert_eq!(all.len(), 4 * MAX_FRAME);
    assert_eq!(call.await.unwrap().unwrap().code, 0);
}

#[tokio::test(start_paused = true)]
async fn what_came_before_the_gateway_went_is_still_given_to_a_slow_reader() {
    for whole in [true, false] {
        let (near, mut far) = duplex(1 << 16);
        let (out, mut pager) = duplex(16);
        let call = tokio::spawn(async move {
            Session::over(near)
                .call(&open(), empty(), out, sink())
                .await
        });
        for _ in 0..3 {
            frames::write(&mut far, &Frame::new(Kind::Data, vec![b'l'; 1000]))
                .await
                .unwrap();
        }
        if whole {
            frames::write(&mut far, &Frame::json(Kind::Exit, &Exit::default()))
                .await
                .unwrap();
        }
        sleep(Duration::from_secs(1)).await;
        drop(far);
        sleep(HEARTBEAT * 5).await; // its pings fail meanwhile
        let mut all = Vec::new();
        pager.read_to_end(&mut all).await.unwrap();
        assert_eq!(all.len(), 3000);
        match call.await.unwrap() {
            Ok(exit) => assert!(whole && exit.code == 0),
            Err(CallError::Broken(_)) => assert!(!whole),
            Err(e) => panic!("{e}"),
        }
    }
}

/// The gateway refuses an upload, then takes nothing more or goes: `Bye`, or `Exit`, is what the
/// user is told, not that a write failed.
#[tokio::test(start_paused = true)]
async fn a_refusal_read_beside_a_failed_write_is_what_the_call_ends_with() {
    let bye = Bye {
        error: "remote.revoked".into(),
        message: "revoked".into(),
    };
    let exit = Exit {
        code: 4,
        error: Some("remote.limit".into()),
        ..Exit::default()
    };
    for gone in [true, false] {
        for said in [Frame::json(Kind::Bye, &bye), Frame::json(Kind::Exit, &exit)] {
            let (near, mut far) = duplex(1024);
            let call = tokio::spawn(async move {
                Session::over(near)
                    .call(&open(), tokio::io::repeat(7), sink(), sink())
                    .await
            });
            frames::read(&mut far).await.unwrap().unwrap();
            sleep(Duration::from_secs(1)).await; // its write waits by now
            frames::write(&mut far, &said).await.unwrap();
            if gone {
                drop(far);
            } else {
                tokio::spawn(async move {
                    sleep(SILENCE * 10).await;
                    drop(far);
                });
            }
            match call.await.unwrap() {
                Err(CallError::Bye(b)) => assert_eq!((b, said.kind), (bye.clone(), Kind::Bye)),
                Ok(e) => assert_eq!((e, said.kind), (exit.clone(), Kind::Exit)),
                Err(e) => panic!("{:?} lost, gone {gone}: {e}", said.kind),
            }
        }
    }
}

#[tokio::test(start_paused = true)]
async fn a_failed_write_with_nothing_said_ends_the_call_soon() {
    let (near, _far) = duplex(1024);
    let (mut session, open) = (Session::over(near), open());
    let call = session.call(&open, tokio::io::repeat(7), sink(), sink());
    let ended = timeout(SILENCE * 2, call).await.expect("it hung");
    assert!(matches!(ended, Err(CallError::Broken(why)) if why.contains("too long")));
}

#[tokio::test(start_paused = true)]
async fn a_slow_reader_does_not_use_up_the_time_for_a_refusal() {
    for round in 0..20 {
        let (near, mut far) = duplex(1024);
        let (out, mut pager) = duplex(16);
        let call = tokio::spawn(async move {
            Session::over(near)
                .call(&open(), tokio::io::repeat(7), out, sink())
                .await
        });
        frames::write(&mut far, &Frame::new(Kind::Data, vec![b'l'; 500]))
            .await
            .unwrap();
        // Its write waits out its minute, then what was read beside it waits on the reader.
        sleep(SILENCE + Duration::from_secs(5)).await;
        let bye = Bye {
            error: "remote.revoked".into(),
            message: "revoked".into(),
        };
        frames::write(&mut far, &Frame::json(Kind::Bye, &bye))
            .await
            .unwrap();
        let mut all = Vec::new();
        pager.read_to_end(&mut all).await.unwrap();
        assert_eq!(all.len(), 500);
        match call.await.unwrap() {
            Err(CallError::Bye(said)) => assert_eq!(said, bye),
            other => panic!("round {round}: {other:?}"),
        }
    }
}
