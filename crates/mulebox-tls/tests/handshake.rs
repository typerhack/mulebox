//! Handshakes as mulebox allows them, and every way one must be refused.

mod common;

use common::{Pki, Refused, handshake, issue, key, now, root};
use mulebox_tls::{
    Algorithm, MAX_LEAF_DAYS, Role, check_session, client_config, peer_fingerprint, server_config,
};
use rustls::crypto::{CryptoProvider, aws_lc_rs};
use rustls::{ClientConfig, HandshakeKind, NamedGroup, RootCertStore, version::TLS13};
use std::sync::Arc;
use time::Duration;

/// The handshake failed at `side` ("Client" or "Server") for the reason named in `why`.
fn refused(
    result: Result<(rustls::Connection, rustls::Connection), Refused>,
    side: &str,
    why: &str,
) {
    let text = format!("{:?}", result.expect_err("the handshake should be refused"));
    assert!(text.starts_with(side) && text.contains(why), "{text}");
}

#[test]
fn a_paired_device_meets_its_gateway_post_quantum() {
    let pki = Pki::new();
    let (c, s) = handshake(pki.client(), pki.server()).expect("handshake");
    check_session(&c).unwrap();
    check_session(&s).unwrap();
    assert_eq!(
        c.negotiated_key_exchange_group().unwrap().name(),
        NamedGroup::X25519MLKEM768
    );
    assert_eq!(peer_fingerprint(&s).unwrap(), pki.device_key.fingerprint());
    assert_eq!(peer_fingerprint(&c).unwrap(), pki.gateway_key.fingerprint());
}

#[test]
fn no_session_is_ever_resumed() {
    let pki = Pki::new();
    let (client, server) = (pki.client(), pki.server());
    for _ in 0..3 {
        let (c, s) = handshake(client.clone(), server.clone()).expect("handshake");
        assert_eq!(c.handshake_kind(), Some(HandshakeKind::Full));
        assert_eq!(s.handshake_kind(), Some(HandshakeKind::Full));
    }
}

#[test]
fn a_classical_key_exchange_is_refused() {
    let pki = Pki::new();
    let classical = Arc::new(CryptoProvider {
        kx_groups: vec![aws_lc_rs::kx_group::X25519, aws_lc_rs::kx_group::SECP256R1],
        ..aws_lc_rs::default_provider()
    });
    let mut roots = RootCertStore::empty();
    roots.add(pki.root.cert().clone()).unwrap();
    let config = ClientConfig::builder_with_provider(classical)
        .with_protocol_versions(&[&TLS13])
        .unwrap()
        .with_root_certificates(roots)
        .with_client_auth_cert(vec![pki.device_cert.clone()], pki.device_key.der())
        .unwrap();
    refused(
        handshake(Arc::new(config), pki.server()),
        "Server",
        "NoKxGroupsInCommon",
    );
}

#[test]
fn a_device_of_another_root_is_refused() {
    let pki = Pki::new();
    let stranger = root();
    let device = key(Algorithm::Ed25519);
    let cert = issue(&stranger, Role::Device, &device);
    let client = client_config(
        pki.root.cert(),
        pki.gateway_key.fingerprint(),
        cert,
        device.der(),
    )
    .unwrap();
    refused(handshake(client, pki.server()), "Server", "UnknownIssuer");
}

#[test]
fn after_the_root_is_replaced_the_old_roots_devices_are_refused() {
    let old = Pki::new();
    let new = Pki::new();
    let client = client_config(
        new.root.cert(),
        new.gateway_key.fingerprint(),
        old.device_cert.clone(),
        old.device_key.der(),
    )
    .unwrap();
    refused(handshake(client, new.server()), "Server", "UnknownIssuer");
}

#[test]
fn a_gateway_key_other_than_the_pinned_one_is_refused() {
    let pki = Pki::new();
    let other = key(Algorithm::Ed25519);
    let server = server_config(
        pki.root.cert(),
        issue(&pki.root, Role::Gateway, &other),
        other.der(),
    )
    .unwrap();
    refused(
        handshake(pki.client(), server),
        "Client",
        "ApplicationVerificationFailure",
    );
}

#[test]
fn a_device_certificate_cannot_serve_as_the_gateway() {
    let pki = Pki::new();
    let server = server_config(
        pki.root.cert(),
        pki.device_cert.clone(),
        pki.device_key.der(),
    )
    .unwrap();
    let client = client_config(
        pki.root.cert(),
        pki.device_key.fingerprint(),
        pki.device_cert.clone(),
        pki.device_key.der(),
    )
    .unwrap();
    refused(handshake(client, server), "Client", "required: ServerAuth");
}

#[test]
fn the_gateway_certificate_cannot_log_in_as_a_device() {
    let pki = Pki::new();
    let client = client_config(
        pki.root.cert(),
        pki.gateway_key.fingerprint(),
        pki.gateway_cert.clone(),
        pki.gateway_key.der(),
    )
    .unwrap();
    refused(
        handshake(client, pki.server()),
        "Server",
        "required: ClientAuth",
    );
}

#[test]
fn an_expired_device_certificate_is_refused() {
    let pki = Pki::new();
    let device = key(Algorithm::Ed25519);
    let then = now() - Duration::days(i64::from(MAX_LEAF_DAYS) + 1);
    let cert = pki
        .root
        .issue(Role::Device, "old", &device.public(), MAX_LEAF_DAYS, then)
        .unwrap();
    let client = client_config(
        pki.root.cert(),
        pki.gateway_key.fingerprint(),
        cert,
        device.der(),
    )
    .unwrap();
    refused(handshake(client, pki.server()), "Server", "Expired");
}

#[test]
fn a_client_with_no_certificate_is_refused() {
    let pki = Pki::new();
    let mut roots = RootCertStore::empty();
    roots.add(pki.root.cert().clone()).unwrap();
    let config = ClientConfig::builder_with_provider(mulebox_tls::provider())
        .with_protocol_versions(&[&TLS13])
        .unwrap()
        .with_root_certificates(roots)
        .with_no_client_auth();
    refused(
        handshake(Arc::new(config), pki.server()),
        "Server",
        "NoCertificatesPresented",
    );
}

#[test]
fn a_peer_naming_no_protocol_is_stopped_after_the_handshake() {
    let pki = Pki::new();
    let mut config = (*pki.client()).clone();
    config.alpn_protocols.clear();
    let (_, s) = handshake(Arc::new(config), pki.server()).expect("rustls lets it through");
    assert!(check_session(&s).is_err());
}

#[test]
fn a_device_key_in_hardware_style_p256_works() {
    let pki = Pki::new();
    let device = key(Algorithm::EcdsaP256);
    let cert = issue(&pki.root, Role::Device, &device);
    let client = client_config(
        pki.root.cert(),
        pki.gateway_key.fingerprint(),
        cert,
        device.der(),
    )
    .unwrap();
    let (_, s) = handshake(client, pki.server()).expect("handshake");
    assert_eq!(peer_fingerprint(&s).unwrap(), device.fingerprint());
}

#[test]
fn keys_are_renewed_within_a_session_and_data_still_flows() {
    use std::io::{Read, Write};
    let pki = Pki::new();
    let (mut c, mut s) = handshake(pki.client(), pki.server()).expect("handshake");
    for round in 0..3 {
        c.refresh_traffic_keys().unwrap();
        c.writer()
            .write_all(format!("ping {round}").as_bytes())
            .unwrap();
        common::pass(&mut c, &mut s).unwrap();
        let mut got = vec![0u8; 6];
        s.reader().read_exact(&mut got).unwrap();
        assert_eq!(got, format!("ping {round}").as_bytes());
        s.refresh_traffic_keys().unwrap();
        s.writer().write_all(b"pong").unwrap();
        common::pass(&mut s, &mut c).unwrap();
        let mut back = [0u8; 4];
        c.reader().read_exact(&mut back).unwrap();
        assert_eq!(&back, b"pong");
    }
}
