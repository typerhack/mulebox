//! A root, a gateway and a device, and a handshake between two ends in memory.

#![allow(dead_code)] // each test file uses its own part of this

use std::sync::Arc;

use mulebox_tls::{
    Algorithm, GATEWAY_NAME, Key, MAX_LEAF_DAYS, Role, TrustRoot, client_config, server_config,
};
use rustls::pki_types::{CertificateDer, ServerName};
use rustls::{ClientConfig, ClientConnection, Connection, ServerConfig, ServerConnection};
use time::OffsetDateTime;

pub struct Pki {
    pub root: TrustRoot,
    pub gateway_key: Key,
    pub gateway_cert: CertificateDer<'static>,
    pub device_key: Key,
    pub device_cert: CertificateDer<'static>,
}

pub fn now() -> OffsetDateTime {
    OffsetDateTime::now_utc()
}

pub fn root() -> TrustRoot {
    TrustRoot::generate(Key::generate(Algorithm::Ed25519).unwrap(), now()).unwrap()
}

pub fn key(algorithm: Algorithm) -> Key {
    Key::generate(algorithm).unwrap()
}

pub fn issue(root: &TrustRoot, role: Role, key: &Key) -> CertificateDer<'static> {
    root.issue(role, "test", &key.public(), MAX_LEAF_DAYS, now())
        .unwrap()
}

impl Pki {
    pub fn new() -> Self {
        let root = root();
        let gateway_key = key(Algorithm::Ed25519);
        let device_key = key(Algorithm::Ed25519);
        Self {
            gateway_cert: issue(&root, Role::Gateway, &gateway_key),
            device_cert: issue(&root, Role::Device, &device_key),
            root,
            gateway_key,
            device_key,
        }
    }

    pub fn server(&self) -> Arc<ServerConfig> {
        server_config(
            self.root.cert(),
            self.gateway_cert.clone(),
            self.gateway_key.der(),
        )
        .unwrap()
    }

    pub fn client(&self) -> Arc<ClientConfig> {
        client_config(
            self.root.cert(),
            self.gateway_key.fingerprint(),
            self.device_cert.clone(),
            self.device_key.der(),
        )
        .unwrap()
    }
}

/// Which end refused, and why.
#[derive(Debug)]
pub enum Refused {
    Client(rustls::Error),
    Server(rustls::Error),
}

/// Runs a handshake between the two configs, moving bytes in memory, to its end or a refusal.
pub fn handshake(
    client: Arc<ClientConfig>,
    server: Arc<ServerConfig>,
) -> Result<(Connection, Connection), Refused> {
    let name = ServerName::try_from(GATEWAY_NAME).unwrap();
    let mut c = Connection::Client(ClientConnection::new(client, name).unwrap());
    let mut s = Connection::Server(ServerConnection::new(server).unwrap());
    for _ in 0..20 {
        pass(&mut c, &mut s).map_err(Refused::Server)?;
        pass(&mut s, &mut c).map_err(Refused::Client)?;
        if !c.is_handshaking() && !s.is_handshaking() && !c.wants_write() && !s.wants_write() {
            return Ok((c, s));
        }
    }
    panic!("the handshake did not end");
}

/// Moves what `from` has to send into `to`, which then processes it.
pub fn pass(from: &mut Connection, to: &mut Connection) -> Result<(), rustls::Error> {
    let mut bytes = Vec::new();
    while from.wants_write() {
        from.write_tls(&mut bytes).unwrap();
    }
    let mut rest = &bytes[..];
    while !rest.is_empty() {
        to.read_tls(&mut rest).unwrap();
        to.process_new_packets()?;
    }
    Ok(())
}
