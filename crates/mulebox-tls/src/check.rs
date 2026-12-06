//! After a handshake: is this the session mulebox allows, and whose key is on the other end.

use rustls::{CommonState, NamedGroup, ProtocolVersion};

use crate::{ALPN, Error, Fingerprint};

/// Refuses a session that is not TLS 1.3 with the hybrid post-quantum group and mulebox's ALPN.
/// The provider allows nothing else, so this is a second lock: a peer that names no ALPN at all
/// gets through rustls, and is stopped here.
///
/// # Errors
/// When any of the three is not as it must be.
pub fn check_session(state: &CommonState) -> Result<(), Error> {
    if state.protocol_version() != Some(ProtocolVersion::TLSv1_3) {
        return Err(Error::Session("not TLS 1.3".into()));
    }
    let group = state
        .negotiated_key_exchange_group()
        .map(rustls::crypto::SupportedKxGroup::name);
    if group != Some(NamedGroup::X25519MLKEM768) {
        return Err(Error::Session(format!(
            "key exchange {group:?}, not X25519MLKEM768"
        )));
    }
    if state.alpn_protocol() != Some(ALPN) {
        return Err(Error::Session(
            "the peer does not speak mulebox-remote/1".into(),
        ));
    }
    Ok(())
}

/// The fingerprint of the key in the peer's certificate, which rustls has already checked against
/// the root: the gateway looks a device up by it, and refuses one revoked or unknown.
///
/// # Errors
/// When the peer sent no certificate, or one that cannot be read.
pub fn peer_fingerprint(state: &CommonState) -> Result<Fingerprint, Error> {
    let cert = state
        .peer_certificates()
        .and_then(<[_]>::first)
        .ok_or_else(|| Error::Session("the peer sent no certificate".into()))?;
    let parsed = webpki::EndEntityCert::try_from(cert)
        .map_err(|e| Error::Certificate(format!("the peer's certificate: {e}")))?;
    Ok(Fingerprint::of_spki(
        parsed.subject_public_key_info().as_ref(),
    ))
}
