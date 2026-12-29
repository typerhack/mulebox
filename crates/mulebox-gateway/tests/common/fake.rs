//! A relay with a mind of its own, and the gateway's service and its one-shot request over a store.

use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
use std::sync::{Arc, Mutex};

use futures_util::{SinkExt as _, StreamExt as _};
use mulebox_gateway::serve::{self, Config};
use mulebox_gateway::{Now, Settings, now, trial};
use serde_json::{Value, json};
use tokio::net::TcpListener;
use tokio_tungstenite::tungstenite::Message;
use tokio_tungstenite::tungstenite::handshake::server::{Request, Response};
use tokio_tungstenite::tungstenite::protocol::CloseFrame;

use super::{TempStore, protected};

/// The relay, on a loopback port.
pub struct Fake {
    pub url: String,
    pub lines: Arc<AtomicUsize>,
    pub heard: Arc<Mutex<Vec<String>>>,
}

/// One that speaks `proto`, says `until`, and closes each line with 4001 when `replaces`.
pub async fn fake(proto: u32, until: Option<Now>, replaces: bool) -> Fake {
    fake_that(proto, until, replaces, Vec::new()).await
}

/// The same, which sends `after` on its control line once it was told the tokens; every line a home opens is
/// taken, and one that answers a device is closed at once, as there is none. What the homes sent is in `heard`.
pub async fn fake_that(proto: u32, until: Option<Now>, replaces: bool, after: Vec<Value>) -> Fake {
    let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
    let url = format!("ws://{}", listener.local_addr().unwrap());
    let lines = Arc::new(AtomicUsize::new(0));
    let heard = Arc::new(Mutex::new(Vec::new()));
    let (count, says) = (lines.clone(), heard.clone());
    tokio::spawn(async move {
        while let Ok((stream, _)) = listener.accept().await {
            count.fetch_add(1, Ordering::SeqCst);
            let (says, mut after) = (says.clone(), after.clone());
            tokio::spawn(async move {
                let answers = AtomicBool::new(false);
                #[allow(clippy::result_large_err, clippy::unnecessary_wraps)]
                let take = |asked: &Request, mut response: Response| {
                    // A line that answers a device speaks version 1, as every relay's does.
                    let accepts = asked.headers().contains_key("mulebox-accept");
                    answers.store(accepts, Ordering::SeqCst);
                    let proto = if accepts { 1 } else { proto };
                    let said = format!("mulebox-relay-{proto}").parse().unwrap();
                    response
                        .headers_mut()
                        .insert("sec-websocket-protocol", said);
                    Ok(response)
                };
                let mut ws = tokio_tungstenite::accept_hdr_async(stream, take)
                    .await
                    .unwrap();
                let answers = answers.load(Ordering::SeqCst);
                let mut hello = json!({"t": "hello", "proto": proto, "relay": "1", "max_message": 65536,
                    "max_devices": 9, "ping_s": 20, "idle_s": 60, "accept_wait_s": 10, "from": "x"});
                if proto > 1 {
                    hello["until"] = json!(until);
                    hello["features"] = json!(["something-new"]);
                }
                ws.send(Message::text(hello.to_string())).await.unwrap();
                if answers {
                    let _ = ws.close(None).await; // no device behind it
                }
                if replaces {
                    let frame = CloseFrame {
                        code: 4001.into(),
                        reason: "".into(),
                    };
                    let _ = ws.close(Some(frame)).await;
                }
                while let Some(Ok(said)) = ws.next().await {
                    let Message::Text(text) = said else { continue };
                    says.lock().unwrap().push(text.to_string());
                    for line in after.drain(..) {
                        ws.send(Message::text(line.to_string())).await.unwrap();
                    }
                }
            });
        }
    });
    Fake { url, lines, heard }
}

/// The service over `t`, until the end of the test.
pub fn service(t: &TempStore) {
    let config = Config {
        store: t.dir.clone(),
        entry: PathBuf::from("/nonexistent/entry.sock"),
        settings: Settings::default(),
        clock: now,
        silence: mulebox_remote::SILENCE,
    };
    tokio::spawn(serve::run(config, std::future::pending()));
}

/// One request as the coordinator sends it, off the test's own thread.
pub async fn said(dir: &Path, line: Value) -> Value {
    let dir = dir.to_owned();
    tokio::task::spawn_blocking(move || {
        trial::answer(&dir, &line.to_string(), now, &protected()).unwrap()
    })
    .await
    .unwrap()
}

/// An address nothing answers at.
pub async fn nobody() -> String {
    let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
    format!("ws://{}", listener.local_addr().unwrap())
}
