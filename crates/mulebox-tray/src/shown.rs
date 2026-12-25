//! What the desktop is shown now, shared by the icon, its menu and the program's loop, and what
//! the desktop asks back.

use std::sync::{Arc, Mutex, MutexGuard, PoisonError};
use std::time::{Duration, Instant};

use tokio::sync::mpsc::UnboundedSender;

use crate::feed::{Said, State};
use crate::menu::{Action, Change, Menu};

/// A Wayland desktop hands over a token just before the click it is for; an older one is stale.
const TOKEN_LASTS: Duration = Duration::from_secs(2);

/// What the owner did in the desktop's bar.
#[derive(Debug, PartialEq, Eq)]
pub enum Asked {
    /// A row was clicked; with the token that lets what it opens come to the front on Wayland.
    Clicked(Action, Option<String>),
    /// The menu was opened, or a notification shown; with what has to run then.
    Opened(Vec<String>),
    /// A command a click ran did not go well; from the program itself.
    Failed(String),
}

#[derive(Debug)]
pub struct Shown {
    pub state: State,
    pub words: String,
    pub menu: Menu,
    seen_run: Option<Vec<String>>,
    token: Option<(Instant, String)>,
}

/// What changed for the desktop.
#[derive(Debug, PartialEq, Eq)]
pub struct Changes {
    pub icon: bool,
    pub words: bool,
    pub menu: Change,
}

#[derive(Clone, Debug)]
pub struct Shared {
    shown: Arc<Mutex<Shown>>,
    asks: UnboundedSender<Asked>,
}

impl Shared {
    #[must_use]
    pub fn new(asks: UnboundedSender<Asked>) -> Self {
        let shown = Shown {
            state: State::Unreachable,
            words: "mulebox".into(),
            menu: Menu::default(),
            seen_run: None,
            token: None,
        };
        Self {
            shown: Arc::new(Mutex::new(shown)),
            asks,
        }
    }

    /// The lock, never held across an await.
    pub fn now(&self) -> MutexGuard<'_, Shown> {
        self.shown.lock().unwrap_or_else(PoisonError::into_inner)
    }

    #[must_use]
    pub fn show(&self, said: &Said) -> Changes {
        let mut now = self.now();
        let changes = Changes {
            icon: now.state != said.state,
            words: now.words != said.words(),
            menu: now.menu.replace(&said.menu),
        };
        now.state = said.state;
        now.seen_run.clone_from(&said.seen_run);
        said.words().clone_into(&mut now.words);
        changes
    }

    pub fn token(&self, token: String) {
        self.now().token = Some((Instant::now(), token));
    }

    /// A click on row `id`; whether there is such a row.
    #[must_use]
    pub fn clicked(&self, id: i32) -> bool {
        let mut now = self.now();
        let known = now.menu.item(id).is_some();
        let Some(action) = now.menu.action(id) else {
            return known;
        };
        let token = now.token.take();
        let fresh = token.filter(|(at, _)| at.elapsed() < TOKEN_LASTS);
        let _ = self
            .asks
            .send(Asked::Clicked(action, fresh.map(|(_, token)| token)));
        true
    }

    pub fn failed(&self, command: String) {
        let _ = self.asks.send(Asked::Failed(command));
    }

    pub fn opened(&self) {
        let seen = self.now().seen_run.clone();
        if let Some(args) = seen {
            self.tell(args);
        }
    }

    /// Runs `args` for this program's own bookkeeping.
    pub fn tell(&self, args: Vec<String>) {
        let _ = self.asks.send(Asked::Opened(args));
    }

    /// A click on a notification.
    pub fn notice_clicked(&self, run: Vec<String>, token: Option<String>) {
        let _ = self.asks.send(Asked::Clicked(Action::Run(run), token));
    }
}
