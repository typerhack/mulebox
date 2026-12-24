//! Running the owner's `mulebox`: always its own arguments as a list, never through a shell.

use std::collections::BTreeMap;
use std::process::Stdio;

use tokio::process::{Child, Command};

/// The `mulebox` this program was started with, and what to run it in.
#[derive(Clone, Debug)]
pub struct Mulebox {
    /// The program and the arguments that come before mulebox's own (`python -m mulebox`).
    command: Vec<String>,
    /// The login's environment, over this program's own.
    pub login: BTreeMap<String, String>,
}

impl Mulebox {
    /// None for an empty command.
    #[must_use]
    pub fn new(command: Vec<String>) -> Option<Self> {
        if command.first().is_none_or(String::is_empty) {
            return None;
        }
        Some(Self {
            command,
            login: BTreeMap::new(),
        })
    }

    fn with(&self, args: &[String]) -> Command {
        let mut command = Command::new(&self.command[0]);
        command
            .args(&self.command[1..])
            .args(args)
            .envs(&self.login)
            .stdin(Stdio::null())
            .stdout(Stdio::null());
        command
    }

    /// The feed, in a process group of its own, so it is stopped with all it started.
    ///
    /// # Errors
    /// The program does not start.
    pub fn follow(&self) -> std::io::Result<Child> {
        self.with(&["status", "--bar", "--menu", "--follow"].map(String::from))
            .stdout(Stdio::piped())
            .process_group(0)
            .spawn()
    }

    /// Runs `args` to its end; its output goes to this program's log. Whether it went well.
    pub async fn run(&self, args: &[String], token: Option<String>) -> bool {
        let mut command = self.with(args);
        if let Some(token) = token {
            command.env("XDG_ACTIVATION_TOKEN", token);
        }
        let why = match command.status().await {
            Ok(status) if status.success() => return true,
            Ok(status) => status.to_string(),
            Err(why) => why.to_string(),
        };
        eprintln!("mulebox-tray: mulebox {}: {why}", args.join(" "));
        false
    }
}
