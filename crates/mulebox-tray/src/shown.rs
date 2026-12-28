//! What the desktop is shown now, shared by the icon, its menu and the program's loop, and what
//! the desktop asks back.

use std::sync::{Arc, Mutex, MutexGuard, PoisonError};
use std::time::{Duration, Instant};

use tokio::sync::mpsc::UnboundedSender;

use crate::feed::{Logo, Row, Said, State};
use crate::held::held;
use crate::menu::{Action, Change, Menu};

/// A Wayland desktop hands over a token just before the click it is for; an older one is stale.
const TOKEN_LASTS: Duration = Duration::from_secs(2);

/// A menu that was opened counts as open this long, for a desktop that never says it closed.
const OPEN_LASTS: Duration = Duration::from_secs(120);

/// What the owner did in the desktop's bar.
#[derive(Debug, PartialEq, Eq)]
pub enum Asked {
    /// A row was clicked; with the token that lets what it opens come to the front on Wayland.
    Clicked(Action, Option<String>),
    /// The menu was opened, or a notification shown; with what has to run then.
    Opened(Vec<String>),
    /// The menu closed, so what waited for that may be drawn.
    Closed,
    /// A click was on a row that is gone.
    Stale,
    /// A command a click ran did not go well; from the program itself.
    Failed(String),
}

#[derive(Debug)]
pub struct Shown {
    pub state: State,
    pub logo: Logo,
    pub relay: bool,
    pub words: String,
    pub label: String,
    pub menu: Menu,
    /// Until when at most the menu is open (None: until it is said to have closed), and its rows then.
    open: Option<(Option<Instant>, Vec<Row>)>,
    seen_run: Option<Vec<String>>,
    token: Option<(Instant, String)>,
}

/// What changed for the desktop.
#[derive(Debug, PartialEq, Eq)]
pub struct Changes {
    pub icon: bool,
    pub words: bool,
    pub label: bool,
    pub menu: Change,
}

impl Changes {
    #[must_use]
    pub fn any(&self) -> bool {
        self.icon || self.words || self.label || self.menu != Change::Nothing
    }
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
            logo: Logo::default(),
            relay: false,
            words: "mulebox".into(),
            label: String::new(),
            menu: Menu::default(),
            open: None,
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
        let open = now
            .open
            .take_if(|(until, _)| until.is_none_or(|until| Instant::now() < until));
        let rows = open
            .as_ref()
            .map(|(_, drawn)| held(drawn, &said.menu, said.running.as_deref()));
        now.open = open;
        let changes = Changes {
            icon: (now.state, now.logo, now.relay) != (said.state, said.logo, said.relay),
            label: now.label != said.label,
            words: now.words != said.words(),
            menu: now.menu.replace(rows.as_deref().unwrap_or(&said.menu)),
        };
        (now.state, now.logo, now.relay) = (said.state, said.logo, said.relay);
        now.label.clone_from(&said.label);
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
            if now.menu.is_gone(id) {
                let _ = self.asks.send(Asked::Stale);
            }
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

    /// The menu opened. `sure`: whoever says so also always says that it closed, or is seen to go.
    pub fn opened(&self, sure: bool) {
        let seen = {
            let mut now = self.now();
            let until = (!sure).then(|| Instant::now() + OPEN_LASTS);
            now.open = Some((until, now.menu.rows().to_vec()));
            now.seen_run.clone()
        };
        if let Some(args) = seen {
            self.tell(args);
        }
    }

    pub fn closed(&self) {
        self.now().open = None;
        let _ = self.asks.send(Asked::Closed);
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
