//! A stand-in for the coordinator's remote entry on a Unix socket.

use std::sync::{Arc, Mutex};
use std::time::Duration;

use mulebox_remote::frames::{self, Exit, Frame, Kind};
use serde_json::{Value, json};
use tokio::io::AsyncWriteExt as _;
use tokio::net::{UnixListener, UnixStream};

/// What the stand-in entry was asked: each request's header, and whether its connection closed.
#[derive(Default)]
pub struct Seen {
    pub headers: Vec<Value>,
    pub closed: usize,
    /// Set: the answer to an upgrade's `release_check` waits until it is not.
    pub hold_check: bool,
}

/// The coordinator's remote entry, stood in for: it echoes a request's input back with the
/// header it got, except `watch`, which streams a line every 50 ms until its connection closes,
/// and `logs`, which sends as many bytes as its body's `bytes` says.
pub async fn stand_in(listener: UnixListener, seen: Arc<Mutex<Seen>>) {
    loop {
        let Ok((stream, _)) = listener.accept().await else {
            return;
        };
        let seen = seen.clone();
        tokio::spawn(async move { answer(stream, &seen).await });
    }
}

async fn answer(mut stream: UnixStream, seen: &Mutex<Seen>) {
    let Ok(Some(open)) = frames::read(&mut stream).await else {
        return;
    };
    let header: Value = serde_json::from_slice(&open.body).unwrap();
    seen.lock().unwrap().headers.push(header.clone());
    let mut input = Vec::new();
    loop {
        match frames::read(&mut stream).await {
            Ok(Some(f)) if f.kind == Kind::Data => input.extend_from_slice(&f.body),
            Ok(Some(f)) if f.kind == Kind::End => break,
            _ => break,
        }
        if header["op"] == "rpc" && input.contains(&b'\n') {
            break;
        }
    }
    let watching =
        serde_json::from_slice::<Value>(input.split(|b| *b == b'\n').next().unwrap_or_default())
            .is_ok_and(|v| v["type"] == "watch");
    if watching {
        while frames::write(&mut stream, &Frame::new(Kind::Data, b"tick\n".to_vec()))
            .await
            .is_ok()
        {
            tokio::time::sleep(Duration::from_millis(50)).await;
        }
        seen.lock().unwrap().closed += 1;
        return;
    }
    let first = if header["op"] == "rpc" {
        input.split(|b| *b == b'\n').next().unwrap_or_default()
    } else {
        &[]
    };
    if let Some(count) = asked_bytes(first) {
        if frames::write_data(&mut stream, &vec![b'l'; count])
            .await
            .is_err()
        {
            seen.lock().unwrap().closed += 1;
            return;
        }
        let _ = frames::write(&mut stream, &Frame::json(Kind::Exit, &Exit::default())).await;
        return;
    }
    if let Some(answer) = release_check(first) {
        while seen.lock().unwrap().hold_check {
            tokio::time::sleep(Duration::from_millis(5)).await;
        }
        let _ = frames::write(&mut stream, &Frame::new(Kind::Data, answer.into_bytes())).await;
        let _ = frames::write(&mut stream, &Frame::json(Kind::Exit, &Exit::default())).await;
        return;
    }
    let reply = json!({
        "header": header,
        "input": input.len(),
        "first": String::from_utf8_lossy(first),
    })
    .to_string();
    let _ = frames::write_data(&mut stream, reply.as_bytes()).await;
    let exit = Exit {
        code: 0,
        project: Some("example-app".into()),
        ..Exit::default()
    };
    let _ = frames::write(&mut stream, &Frame::json(Kind::Exit, &exit)).await;
    let _ = stream.shutdown().await;
}

fn asked_bytes(first: &[u8]) -> Option<usize> {
    let line: Value = serde_json::from_slice(first).ok()?;
    let count = line["body"]["bytes"].as_u64()?;
    (line["type"] == "logs").then(|| usize::try_from(count).unwrap())
}

/// The coordinator's answer to an upgrade's `release_check`: it can, except for 9.9.9, which the
/// node already runs.
fn release_check(first: &[u8]) -> Option<String> {
    let line: Value = serde_json::from_slice(first).ok()?;
    if line["type"] != "upgrade" || line["body"]["action"] != "release_check" {
        return None;
    }
    let reply = if line["body"]["version"] == "9.9.9" {
        json!({"type": "error", "body": {"error_code": "upgrade.not_newer",
                                         "message": "build-1 already runs mulebox (9.9.9)"}})
    } else {
        json!({"type": "upgrade_ok", "body": {"can": true}})
    };
    Some(format!("{reply}\n"))
}
