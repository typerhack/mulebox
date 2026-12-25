//! Keeps the feed running: starts it, reads its lines, starts it again with longer and longer
//! waits when it ends, and says when nothing was heard for so long that the last rows are old.

use std::time::Duration;

use rustix::process::{Pid, Signal, WaitId, WaitIdOptions, kill_process_group, waitid};
use tokio::io::{AsyncBufReadExt as _, BufReader, Lines};
use tokio::process::{Child, ChildStdout};
use tokio::time::{Instant, sleep, sleep_until};

use crate::feed::{Said, State};
use crate::mulebox::Mulebox;

/// How long a feed asked to stop may take, before it is killed.
const PATIENCE: Duration = Duration::from_secs(5);
/// How often a feed asked to stop is looked at.
const LOOK: Duration = Duration::from_millis(20);

/// The waits and patience, shorter in tests.
#[derive(Clone, Copy, Debug)]
pub struct Pace {
    /// Before the first new start; doubled for each next one, up to `longest`.
    pub first: Duration,
    pub longest: Duration,
    /// With no feed that has spoken, the last rows are old after this.
    pub lost: Duration,
    /// A feed that runs and is silent for this long is taken to hang, and is started again. It
    /// speaks at least each minute, as "Updated 14:02" changes.
    pub hung: Duration,
}

impl Default for Pace {
    fn default() -> Self {
        Self {
            first: Duration::from_secs(1),
            longest: Duration::from_secs(30),
            lost: Duration::from_secs(60),
            hung: Duration::from_secs(300),
        }
    }
}

#[derive(Debug, PartialEq, Eq)]
pub enum Heard {
    Said(Said),
    /// Nothing for a while; told once, until a line comes again.
    Silence,
}

#[derive(Debug)]
struct Running {
    child: Child,
    lines: Lines<BufReader<ChildStdout>>,
    since: Instant,
    spoke: bool,
}

#[derive(Debug)]
pub struct Feeder {
    pace: Pace,
    running: Option<Running>,
    start_at: Instant,
    wait: Duration,
    /// The last line, or the start of this program.
    heard: Instant,
    silent: bool,
}

impl Feeder {
    #[must_use]
    pub fn new(pace: Pace) -> Self {
        let now = Instant::now();
        Self {
            pace,
            running: None,
            start_at: now,
            wait: pace.first,
            heard: now,
            silent: false,
        }
    }

    /// The next thing to show. Dropping it half way loses nothing.
    pub async fn next(&mut self, mulebox: &Mulebox) -> Heard {
        loop {
            let (lost, hung) = (self.lost_at(), self.hung_at());
            tokio::select! {
                line = read(self.running.as_mut()) => {
                    if let Some(said) = self.took(line) {
                        return Heard::Said(self.newest(said).await);
                    }
                }
                () = sleep_until(self.start_at), if self.running.is_none() => self.start(mulebox),
                () = sleep_until(hung), if self.running.is_some() => {
                    eprintln!("mulebox-tray: the feed is silent; starting it again");
                    self.ended();
                }
                () = sleep_until(lost), if !self.silent => {
                    self.silent = true;
                    return Heard::Silence;
                }
            }
        }
    }

    /// `said`, or the last of the lines that already wait behind it: only the newest is true.
    async fn newest(&mut self, mut said: Said) -> Said {
        loop {
            tokio::select! {
                biased;
                line = read(self.running.as_mut()) => {
                    if let Some(newer) = self.took(line) {
                        said = newer;
                    }
                }
                () = std::future::ready(()) => return said,
            }
        }
    }

    /// Asks again now: a new feed answers with what is true this moment.
    pub fn refresh(&mut self) {
        self.stop();
        self.wait = self.pace.first;
        self.start_at = Instant::now();
    }

    /// Stops the feed, with what it started. It starts again with the next `next`.
    pub fn stop(&mut self) {
        if let Some(mut running) = self.running.take() {
            // Its number is known only while it has not been waited for, so it is still its own.
            let id = running.child.id().and_then(|id| i32::try_from(id).ok());
            let group = id.and_then(Pid::from_raw);
            if let Some(group) = group {
                let _ = kill_process_group(group, Signal::TERM);
            }
            tokio::spawn(async move {
                if let Some(group) = group {
                    let until = Instant::now() + PATIENCE;
                    while !has_ended(group) && Instant::now() < until {
                        sleep(LOOK).await;
                    }
                    // Also when it ended in time: a program it was just starting may have missed
                    // the first signal, and would run on with nobody to stop it.
                    let _ = kill_process_group(group, Signal::KILL);
                }
                let _ = running.child.wait().await;
            });
        }
    }

    /// As if just started: for a tray that comes back after a long time without one.
    pub fn begin(&mut self) {
        self.refresh();
        self.heard = Instant::now();
        self.silent = false;
    }

    fn lost_at(&self) -> Instant {
        let spoke = self.running.as_ref().is_some_and(|r| r.spoke);
        self.heard
            + if spoke {
                self.pace.hung
            } else {
                self.pace.lost
            }
    }

    fn hung_at(&self) -> Instant {
        let since = self.running.as_ref().map_or(self.heard, |r| r.since);
        self.heard.max(since) + self.pace.hung
    }

    fn start(&mut self, mulebox: &Mulebox) {
        let started = mulebox.follow().and_then(|mut child| {
            let out = child.stdout.take().ok_or(std::io::ErrorKind::BrokenPipe)?;
            Ok((child, BufReader::new(out).lines()))
        });
        match started {
            Ok((child, lines)) => {
                self.running = Some(Running {
                    child,
                    lines,
                    since: Instant::now(),
                    spoke: false,
                });
            }
            Err(why) => {
                eprintln!("mulebox-tray: mulebox does not start: {why}");
                self.wait_longer();
            }
        }
    }

    /// One read of the feed: a line, or its end.
    fn took(&mut self, line: Option<String>) -> Option<Said> {
        let Some(line) = line else {
            self.ended();
            return None;
        };
        match Said::read(&line) {
            Ok(said) => {
                // What the CLI remembers, printed as it starts: worth showing, but no sign of life.
                // A feed that dies right after it each time must still end as unreachable.
                let spoke = self.running.as_ref().is_some_and(|r| r.spoke);
                if said.old && !spoke && said.state != State::Unreachable {
                    return (!self.silent).then_some(said);
                }
                self.heard = Instant::now();
                self.silent = false;
                if let Some(running) = &mut self.running {
                    running.spoke = true;
                }
                Some(said)
            }
            Err(why) => {
                eprintln!("mulebox-tray: not a line of the feed: {why}");
                None
            }
        }
    }

    fn ended(&mut self) {
        // One that ran well for a while is started again soon; one that ends at once is not.
        if self
            .running
            .as_ref()
            .is_some_and(|r| r.spoke && r.since.elapsed() > self.pace.lost)
        {
            self.wait = self.pace.first;
        }
        if self.wait == self.pace.first {
            eprintln!("mulebox-tray: `mulebox status --bar --follow` ended; starting it again");
        }
        self.stop();
        self.wait_longer();
    }

    fn wait_longer(&mut self) {
        self.start_at = Instant::now() + self.wait;
        self.wait = (self.wait * 2).min(self.pace.longest);
    }
}

impl Drop for Feeder {
    fn drop(&mut self) {
        self.stop();
    }
}

/// Whether the child ended. It is not waited for yet, so its number stays its own until then.
fn has_ended(child: Pid) -> bool {
    let look = WaitIdOptions::EXITED | WaitIdOptions::NOHANG | WaitIdOptions::NOWAIT;
    !matches!(waitid(WaitId::Pid(child), look), Ok(None))
}

async fn read(running: Option<&mut Running>) -> Option<String> {
    match running {
        Some(running) => running.lines.next_line().await.ok().flatten(),
        None => std::future::pending().await,
    }
}
