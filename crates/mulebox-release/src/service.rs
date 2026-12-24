//! A program's service, restarted after an upgrade and watched: [`Systemd`] on a node, a stand-in
//! in the tests. Each call names the unit (layout.rs, `Program::unit`).

use std::process::Command;
use std::time::{Duration, Instant};

pub trait Service {
    /// # Errors
    /// The restart failing.
    fn restart(&self, unit: &str) -> Result<(), String>;
    /// Running steadily for a while after a restart.
    ///
    /// # Errors
    /// Not running, or restarted by systemd meanwhile (it crashed).
    fn steady(&self, unit: &str) -> Result<(), String>;
}

pub struct Systemd {
    pub watch: Duration,
}

impl Systemd {
    /// Each service watched 30 s after its restart.
    #[must_use]
    pub fn new() -> Self {
        Self {
            watch: Duration::from_secs(30),
        }
    }

    fn systemctl(args: &[&str], unit: &str) -> Result<String, String> {
        let program = ["/usr/bin/systemctl", "/bin/systemctl"]
            .into_iter()
            .find(|p| std::path::Path::new(p).exists())
            .ok_or("systemctl is not here")?;
        let out = Command::new(program)
            .args(args)
            .arg(unit)
            .env_clear()
            .output()
            .map_err(|e| format!("systemctl: {e}"))?;
        let text = String::from_utf8_lossy(&out.stdout).trim().to_owned();
        if out.status.success() {
            Ok(text)
        } else {
            Err(format!(
                "systemctl {}: {}",
                args.join(" "),
                String::from_utf8_lossy(&out.stderr).trim()
            ))
        }
    }

    /// The gateway with no service here yet: a node that only has 2FA (M35.3), where it runs once
    /// a request. There is nothing to restart or watch. The slices service is never without one.
    fn no_unit(unit: &str) -> Result<bool, String> {
        if unit != "mulebox-gateway.service" {
            return Ok(false);
        }
        Self::systemctl(&["show", "--property=LoadState", "--value"], unit)
            .map(|state| state == "not-found")
    }

    fn restarts(unit: &str) -> Result<String, String> {
        Self::systemctl(&["show", "--property=NRestarts", "--value"], unit)
    }
}

impl Default for Systemd {
    fn default() -> Self {
        Self::new()
    }
}

impl Service for Systemd {
    fn restart(&self, unit: &str) -> Result<(), String> {
        if Self::no_unit(unit)? {
            return Ok(());
        }
        Self::systemctl(&["restart"], unit).map(|_| ())
    }

    fn steady(&self, unit: &str) -> Result<(), String> {
        if Self::no_unit(unit)? {
            return Ok(());
        }
        let before = Self::restarts(unit)?;
        let end = Instant::now() + self.watch;
        while Instant::now() < end {
            std::thread::sleep(Duration::from_secs(1));
            if Self::systemctl(&["is-active", "--quiet"], unit).is_err() {
                return Err(format!("{unit} stopped after the upgrade"));
            }
            if Self::restarts(unit)? != before {
                return Err(format!(
                    "{unit} crashed and was restarted after the upgrade"
                ));
            }
        }
        Ok(())
    }
}
