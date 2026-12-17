//! `--setup <user>`: its settings and its sudoers rule, put in place only once visudo took it.

use std::fs;

use mulebox_release::layout::{Layout, Program};
use mulebox_release::setup;

fn layout(dir: &std::path::Path) -> Layout {
    Layout {
        gateway: Program {
            name: "mulebox-gateway",
            lib: dir.join("lib"),
            link: dir.join("bin/mulebox-gateway"),
            unit: "mulebox-gateway.service",
        },
        slices: Program {
            name: "mulebox-slices",
            lib: dir.join("slices-lib"),
            link: dir.join("bin/mulebox-slices"),
            unit: "mulebox-slices.service",
        },
        upgrader: "/usr/local/sbin/mulebox-gateway-upgrade".into(),
        conf: dir.join("etc/mulebox/gateway-upgrade.conf"),
        sudoers: dir.join("sudoers.d/mulebox-gateway-upgrade"),
    }
}

#[test]
fn the_rule_allows_the_upgrader_with_no_argument_for_that_user_only() {
    let dir = std::env::temp_dir().join(format!("mbs-{}", std::process::id()));
    let _ = fs::remove_dir_all(&dir);
    fs::create_dir_all(dir.join("sudoers.d")).unwrap();
    let passwd = dir.join("passwd");
    fs::write(
        &passwd,
        "root:x:0:0:root:/root:/bin/sh\nalice:x:1000:1000::/home/alice:/bin/bash\n",
    )
    .unwrap();
    let l = layout(&dir);
    let folder = setup::run(&l, "alice", &passwd, std::path::Path::new("/usr/bin/true")).unwrap();
    assert_eq!(folder, std::path::Path::new("/home/alice/.mulebox/upgrade"));
    assert_eq!(setup::staging(&l).unwrap(), folder);
    let rule = fs::read_to_string(&l.sudoers).unwrap();
    assert!(
        rule.contains("alice ALL=(root) NOPASSWD: /usr/local/sbin/mulebox-gateway-upgrade \"\"\n")
    );
    // visudo refusing it leaves nothing in place; odd or unknown names are refused.
    fs::remove_file(&l.sudoers).unwrap();
    assert!(setup::run(&l, "alice", &passwd, std::path::Path::new("/usr/bin/false")).is_err());
    assert!(!l.sudoers.exists());
    for user in ["bob", "Alice", "al ice", "../x", ""] {
        assert!(
            setup::run(&l, user, &passwd, std::path::Path::new("/usr/bin/true")).is_err(),
            "{user}"
        );
    }
}
