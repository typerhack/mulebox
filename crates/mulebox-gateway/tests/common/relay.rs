//! A relay (crates/mulebox-relay, as on a VPS) in this process, on a loopback port, with one home.

use std::net::SocketAddr;
use std::path::PathBuf;

use mulebox_relay::config::Settings;
use mulebox_relay::hub::Hub;
use mulebox_relay::{homes, server};
use tokio::net::TcpListener;
use tokio::runtime::Runtime;

use super::serve::short_dir;

/// Runs until it is dropped, or stopped.
pub struct Relay {
    pub addr: SocketAddr,
    pub home_token: String,
    pub state: PathBuf,
    /// Its own, as a process of its own would be: stopped, its connections go with it.
    runtime: Option<Runtime>,
}

impl Relay {
    pub fn start(tag: &str) -> Self {
        let state = short_dir(&format!("{tag}-relay"));
        std::fs::set_permissions(&state, std::os::unix::fs::PermissionsExt::from_mode(0o700))
            .unwrap();
        let home_token = homes::add(&state, "home-a", false).unwrap();
        let settings = Settings {
            listen: "127.0.0.1:0".parse().unwrap(),
            state: state.clone(),
            status_file: None,
            ..Settings::default()
        };
        let listener = std::net::TcpListener::bind(settings.listen).unwrap();
        listener.set_nonblocking(true).unwrap();
        let addr = listener.local_addr().unwrap();
        let runtime = Runtime::new().unwrap();
        runtime.spawn(async move {
            let listener = TcpListener::from_std(listener).unwrap();
            server::serve(listener, Hub::new(settings), std::future::pending()).await;
        });
        Self {
            addr,
            home_token,
            state,
            runtime: Some(runtime),
        }
    }

    pub fn url(&self) -> String {
        format!("ws://{}", self.addr)
    }

    /// As `mulebox away off` on the VPS: nothing answers at its address any more.
    pub fn stop(&mut self) {
        if let Some(runtime) = self.runtime.take() {
            runtime.shutdown_background();
        }
    }
}

impl Drop for Relay {
    fn drop(&mut self) {
        self.stop();
        let _ = std::fs::remove_dir_all(&self.state);
    }
}
