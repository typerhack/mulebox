//! The gateway's side: client certificates required, from mulebox's root only.

use std::sync::Arc;

use rustls::pki_types::{CertificateDer, PrivateKeyDer};
use rustls::server::{NoServerSessionStorage, WebPkiClientVerifier};
use rustls::{RootCertStore, ServerConfig, version::TLS13};

use crate::{ALPN, Error, provider};

/// The gateway's TLS settings. A client must show a certificate the root issued for logging in;
/// whether its key is still a known, unrevoked device is the gateway's next check, by
/// [`peer_fingerprint`](crate::peer_fingerprint). No session is ever resumed and no early data is
/// taken, so every connection is a full handshake with fresh keys.
///
/// # Errors
/// When rustls refuses the root, the certificate or the key.
pub fn server_config(
    root: &CertificateDer<'static>,
    gateway_cert: CertificateDer<'static>,
    gateway_key: PrivateKeyDer<'static>,
) -> Result<Arc<ServerConfig>, Error> {
    let provider = provider();
    let mut roots = RootCertStore::empty();
    roots.add(root.clone())?;
    let verifier = WebPkiClientVerifier::builder_with_provider(Arc::new(roots), provider.clone())
        .build()
        .map_err(|e| Error::Certificate(format!("client verifier: {e}")))?;
    let mut config = ServerConfig::builder_with_provider(provider)
        .with_protocol_versions(&[&TLS13])?
        .with_client_cert_verifier(verifier)
        .with_single_cert(vec![gateway_cert], gateway_key)?;
    config.alpn_protocols = vec![ALPN.to_vec()];
    config.session_storage = Arc::new(NoServerSessionStorage {});
    config.send_tls13_tickets = 0;
    config.max_early_data_size = 0;
    Ok(Arc::new(config))
}
