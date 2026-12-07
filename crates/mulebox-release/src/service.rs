//! The gateway's service, restarted after an upgrade and watched: [`Systemd`] on a node, a stand-in
//! in the tests.

use std::process::Command;
use std::time::{Duration, Instant};

pub trait Service {
    /// # Errors
    /// The restart failing.
    fn restart(&self) -> Result<(), String>;
    /// Running steadily for a while after a restart.
    ///
    /// # Errors
    /// Not running, or restarted by systemd meanwhile (it crashed).
    fn steady(&self) -> Result<(), String>;
}

pub struct Systemd {
    pub unit: &'static str,
    pub watch: Duration,
}

impl Systemd {
    #[must_use]
    pub fn gateway() -> Self {
        Self {
            unit: "mulebox-gateway.service",
            watch: Duration::from_secs(30),
        }
    }

    fn systemctl(&self, args: &[&str]) -> Result<String, String> {
        let program = ["/usr/bin/systemctl", "/bin/systemctl"]
            .into_iter()
            .find(|p| std::path::Path::new(p).exists())
            .ok_or("systemctl is not here")?;
        let out = Command::new(program)
            .args(args)
            .arg(self.unit)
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

    fn restarts(&self) -> Result<String, String> {
        self.systemctl(&["show", "--property=NRestarts", "--value"])
    }
}

impl Service for Systemd {
    fn restart(&self) -> Result<(), String> {
        self.systemctl(&["restart"]).map(|_| ())
    }

    fn steady(&self) -> Result<(), String> {
        let before = self.restarts()?;
        let end = Instant::now() + self.watch;
        while Instant::now() < end {
            std::thread::sleep(Duration::from_secs(1));
            if self.systemctl(&["is-active", "--quiet"]).is_err() {
                return Err(format!("{} stopped after the upgrade", self.unit));
            }
            if self.restarts()? != before {
                return Err(format!(
                    "{} crashed and was restarted after the upgrade",
                    self.unit
                ));
            }
        }
        Ok(())
    }
}
