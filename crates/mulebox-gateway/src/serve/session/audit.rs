//! A session's lines in the requests log (log.rs): one per request, with how it went.

use mulebox_remote::frames;

use super::super::exec::Exec;
use super::super::log::{self, Line};
use super::Session;

impl Session {
    pub(super) fn record<'a>(
        &'a self,
        exec: &'a Exec,
        outcome: &'a str,
        exit: Option<&'a frames::Exit>,
        why: Option<&'a str>,
    ) {
        let mut line = Line {
            op: Some(&exec.open.op),
            message: exec.message.as_deref(),
            project: exit
                .and_then(|e| e.project.as_deref())
                .or(exec.project.as_deref()),
            digest: exec.digest(),
            error: why,
            ..Line::default()
        };
        if let Some(exit) = exit {
            self.log(line, outcome, exit);
        } else {
            line.outcome = Some(outcome);
            self.write(line);
        }
    }

    pub(super) fn log<'a>(&'a self, mut line: Line<'a>, outcome: &'a str, exit: &'a frames::Exit) {
        line.outcome = Some(outcome);
        line.exit = Some(exit.code);
        line.error = line.error.or(exit.error.as_deref());
        self.write(line);
    }

    fn write<'a>(&'a self, mut line: Line<'a>) {
        line.at = self.shared.now();
        line.event = "request";
        line.device = Some(&self.device.name);
        log::write(&self.shared.dir, &line);
    }
}
