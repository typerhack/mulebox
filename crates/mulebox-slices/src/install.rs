//! The files the one-time install writes, printed by the binary itself so the install script
//! never formats them in shell (docs/design.md, A boost that reaches every part of a job,
//! Installed once, opt-in):
//!
//! - [`service_unit`]: `/etc/systemd/system/mulebox-slices.service`. Root, with only `CAP_CHOWN`
//!   (to give the socket to the owner), no network, no `Environment=`. No `SystemCallFilter=
//!   ~@privileged`: tried on systemd 255, it killed the service with SIGSYS.
//! - [`slice_unit`]: `/etc/systemd/system/mulebox.slice`, every job's parent, weighed against
//!   `user.slice` and `system.slice` by the node's `slice_weight`.
//! - [`config`]: `/etc/mulebox/slices.toml`, read back by [`crate::config::parse`].

use crate::PROTOCOLS;
use crate::protocol::SHARE;

/// Where the binary is linked, as the upgrader switches it (crates/mulebox-release).
pub const LINK: &str = "/usr/local/sbin/mulebox-slices";

/// The service's unit file.
#[must_use]
pub fn service_unit() -> String {
    format!(
        "\
# Written by `mulebox-slices systemd-unit` (docs/design.md, A boost that reaches every part of a
# job). Root, to ask systemd for units in mulebox.slice; it runs nothing itself.
[Unit]
Description=mulebox job slices
After=dbus.service

[Service]
ExecStart={LINK} serve
Restart=on-failure
RestartSec=2s
SyslogIdentifier=mulebox-slices
RuntimeDirectory=mulebox-slices
RuntimeDirectoryMode=0700
RuntimeDirectoryPreserve=no
CapabilityBoundingSet=CAP_CHOWN
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
PrivateDevices=yes
PrivateNetwork=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectKernelLogs=yes
ProtectControlGroups=yes
ProtectClock=yes
ProtectHostname=yes
RestrictAddressFamilies=AF_UNIX
RestrictNamespaces=yes
RestrictRealtime=yes
RestrictSUIDSGID=yes
LockPersonality=yes
MemoryDenyWriteExecute=yes
SystemCallArchitectures=native
SystemCallFilter=@system-service
UMask=0077

[Install]
WantedBy=multi-user.target
"
    )
}

/// `mulebox.slice` with its CPU and IO weight.
///
/// # Errors
/// A weight outside 10 to 100, as `share` refuses it.
pub fn slice_unit(weight: u64) -> Result<String, String> {
    if !SHARE.contains(&weight) {
        return Err(format!(
            "the weight is {} to {}, not {weight}",
            SHARE.start(),
            SHARE.end()
        ));
    }
    Ok(format!(
        "\
# Written by `mulebox-slices slice-unit` (docs/design.md, A boost that reaches every part of a
# job). Every job's slice is under this one; its weight is the node's `slice_weight`.
[Unit]
Description=mulebox jobs, each in a slice of its own
Before=slices.target

[Slice]
CPUWeight={weight}
IOWeight={weight}
"
    ))
}

/// `/etc/mulebox/slices.toml` for the owner.
///
/// # Errors
/// Root as the owner: every unit runs as the owner.
pub fn config(uid: u32, gid: u32) -> Result<String, String> {
    if uid == 0 || gid == 0 {
        return Err("the owner may not be root: every unit runs as the owner".into());
    }
    let protocols = PROTOCOLS
        .iter()
        .map(u32::to_string)
        .collect::<Vec<_>>()
        .join(", ");
    Ok(format!(
        "# Written by `mulebox-slices config` (docs/design.md, A boost that reaches every part of a job).\n\
         owner_uid = {uid}\nowner_gid = {gid}\nprotocols = [{protocols}]\n"
    ))
}

#[cfg(test)]
mod tests {
    use super::{config, service_unit, slice_unit};

    #[test]
    fn the_service_has_no_environment_and_holds_its_hardening() {
        let unit = service_unit();
        assert!(!unit.contains("Environment"));
        for line in [
            "ExecStart=/usr/local/sbin/mulebox-slices serve",
            "CapabilityBoundingSet=CAP_CHOWN",
            "NoNewPrivileges=yes",
            "ProtectSystem=strict",
            "ProtectHome=yes",
            "PrivateNetwork=yes",
            "RestrictAddressFamilies=AF_UNIX",
            "SystemCallFilter=@system-service",
            "RuntimeDirectory=mulebox-slices",
            "UMask=0077",
        ] {
            assert!(unit.lines().any(|l| l == line), "{line}");
        }
        assert!(!unit.contains("~@privileged"));
    }

    #[test]
    fn the_slice_takes_a_weight_from_10_to_100() {
        let unit = slice_unit(50).unwrap();
        assert!(unit.lines().any(|l| l == "CPUWeight=50"));
        assert!(unit.lines().any(|l| l == "IOWeight=50"));
        assert!(slice_unit(10).is_ok() && slice_unit(100).is_ok());
        assert!(slice_unit(9).is_err() && slice_unit(101).is_err());
    }

    #[test]
    fn the_config_reads_back_and_never_names_root() {
        let c = crate::config::parse(&config(1000, 1001).unwrap()).unwrap();
        assert_eq!(
            (c.owner_uid, c.owner_gid, c.protocols),
            (1000, 1001, crate::PROTOCOLS.to_vec())
        );
        assert!(config(0, 1000).is_err() && config(1000, 0).is_err());
    }
}
