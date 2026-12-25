//! The program's loop: the feed's lines to the desktop, the owner's clicks to `mulebox`.

use std::path::Path;

use tokio::signal::unix::{SignalKind, signal};
use tokio::sync::mpsc::{UnboundedSender, unbounded_channel};
use tokio::sync::watch;
use zbus::Connection;
use zbus::fdo::{RequestNameFlags, RequestNameReply};
use zbus::names::WellKnownName;

use crate::bus::watcher::{self, Tray};
use crate::bus::{Served, login, notify};
use crate::feed::{Notice, Said};
use crate::feeder::{Feeder, Heard, Pace};
use crate::menu::Action;
use crate::mulebox::Mulebox;
use crate::shown::{Asked, Shared};
use crate::{icons, silence, trouble};

/// One of these per login: a second would put a second mule in the bar.
const ONE: &str = "io.github.typerhack.mulebox.Tray";

struct App {
    bus: Connection,
    mulebox: Mulebox,
    feeder: Feeder,
    shared: Shared,
    served: Served,
    /// To the task that shows notifications.
    notices: UnboundedSender<Vec<Notice>>,
    /// The icon's own bus name, as the tray is told it.
    service: String,
    tray: Tray,
    /// The tray that has been told of the icon.
    told: Option<String>,
    /// The feed's last object.
    last: Option<Said>,
    /// What is shown, but for `failed`.
    drawn: Option<Said>,
    /// The last click's command, if it did not go well.
    failed: Option<String>,
}

/// Draws the icon until this program is told to stop. With no tray on the desktop it waits for
/// one, and runs no feed meanwhile.
///
/// # Errors
/// There is no session bus, or it went away.
pub async fn run(mulebox: Mulebox, icons_folder: Option<&Path>, pace: Pace) -> zbus::Result<()> {
    let bus = Connection::session().await?;
    if !is_first(&bus).await? {
        eprintln!("mulebox-tray: already in the bar");
        return Ok(());
    }
    let folder = icons_folder.filter(|folder| match icons::write(folder) {
        Ok(()) => true,
        Err(why) => {
            eprintln!("mulebox-tray: {}: {why}", folder.display());
            false
        }
    });
    let (ask, mut asked) = unbounded_channel();
    let shared = Shared::new(ask);
    let icons = folder.map_or(String::new(), |f| f.display().to_string());
    let served = Served::at(&bus, &shared, &icons).await?;
    let service = format!("org.kde.StatusNotifierItem-{}-1", std::process::id());

    let (notices, to_tell) = unbounded_channel();
    tokio::spawn(notify::serve(bus.clone(), shared.clone(), icons, to_tell));
    let (trays, mut tray_changed) = watch::channel(());
    let mut follows = tokio::spawn(watcher::follow(bus.clone(), move || {
        let _ = trays.send(());
    }));
    let mut stop = signal(SignalKind::terminate())?;
    let mut interrupt = signal(SignalKind::interrupt())?;
    let mut app = App {
        bus,
        mulebox,
        feeder: Feeder::new(pace),
        shared,
        served,
        notices,
        service,
        tray: Tray::default(),
        told: None,
        last: None,
        drawn: None,
        failed: None,
    };
    loop {
        tokio::select! {
            _ = stop.recv() => return Ok(()),
            _ = interrupt.recv() => return Ok(()),
            end = &mut follows => {
                end.map_err(|why| zbus::Error::Failure(why.to_string()))??;
                return Err(zbus::Error::Failure("the session bus went away".into()));
            }
            Ok(()) = tray_changed.changed() => app.look().await?,
            heard = app.feeder.next(&app.mulebox), if app.tray.shows() => app.heard(heard).await?,
            Some(asked) = asked.recv() => app.asked(asked).await?,
        }
    }
}

async fn is_first(bus: &Connection) -> zbus::Result<bool> {
    let name = WellKnownName::try_from(ONE)?;
    let flags = RequestNameFlags::DO_NOT_QUEUE;
    match bus.request_name_with_flags(name, flags).await {
        Ok(reply) => Ok(reply != RequestNameReply::Exists),
        Err(zbus::Error::NameTaken) => Ok(false),
        Err(why) => Err(why),
    }
}

impl App {
    /// A tray came, went, or is another one.
    async fn look(&mut self) -> zbus::Result<()> {
        let had = std::mem::replace(&mut self.tray, watcher::look(&self.bus).await?);
        if had.panel && !self.tray.panel {
            self.shared.closed(); // it can no longer say so itself
        }
        if self.tray.shows() && !had.shows() {
            self.mulebox.login = login::environment(&self.bus).await;
            self.feeder.begin();
        }
        if had.shows() && !self.tray.shows() {
            self.feeder.stop();
        }
        self.register().await;
        Ok(())
    }

    /// Tells a tray that does not know the icon yet, once there is something to show. With
    /// mulebox's own panel there the icon is taken away; the panel gone, whyever, the tray gets it
    /// back.
    async fn register(&mut self) {
        if self.tray.panel {
            self.served.take_icon().await;
            self.told = None;
            return;
        }
        if self.drawn.is_none() || self.tray.watcher.is_none() || self.told == self.tray.watcher {
            return;
        }
        match self.tell_tray().await {
            Ok(()) => self.told.clone_from(&self.tray.watcher),
            Err(why) => eprintln!("mulebox-tray: the tray did not take the icon: {why}"),
        }
    }

    async fn tell_tray(&mut self) -> zbus::Result<()> {
        if self.served.icon().is_none() {
            let bus = Connection::session().await?;
            bus.request_name(self.service.as_str()).await?;
            self.served.put_icon(bus).await?;
        }
        match self.served.icon() {
            Some(bus) => watcher::register(bus, &self.service).await,
            None => Ok(()),
        }
    }

    async fn heard(&mut self, heard: Heard) -> zbus::Result<()> {
        let said = match heard {
            Heard::Silence => silence::said(self.last.as_ref()),
            Heard::Said(said) => {
                self.last = Some(said.clone());
                if !said.notices.is_empty() {
                    let _ = self.notices.send(said.notices.clone());
                }
                said
            }
        };
        self.drawn = Some(said);
        self.draw().await?;
        self.register().await;
        Ok(())
    }

    async fn draw(&mut self) -> zbus::Result<()> {
        let Some(said) = &self.drawn else {
            return Ok(());
        };
        let said = trouble::over(said, self.failed.as_deref());
        let changes = self.shared.show(&said);
        self.served.tell(&changes).await
    }

    async fn asked(&mut self, asked: Asked) -> zbus::Result<()> {
        let (action, token) = match asked {
            Asked::Opened(args) => {
                let mulebox = self.mulebox.clone();
                tokio::spawn(async move { mulebox.run(&args, None).await });
                return Ok(());
            }
            Asked::Closed => return self.draw().await,
            Asked::Stale => {
                self.failed = Some(trouble::STALE.into());
                return self.draw().await;
            }
            Asked::Failed(command) => {
                self.failed = Some(command);
                return self.draw().await;
            }
            Asked::Clicked(action, token) => (action, token),
        };
        // A new click: what the last one did is no longer the news.
        if self.failed.take().is_some() {
            self.draw().await?;
        }
        match action {
            Action::Run(args) => {
                self.mulebox.login = login::environment(&self.bus).await;
                self.start(args, token);
            }
            Action::Own(own) => match own.as_str() {
                "refresh" => self.feeder.refresh(),
                // The CLI keeps what was hidden and when, and stops this program.
                "hide" => self.start(["tray", "hide"].map(String::from).into(), None),
                "hide-until-login" => {
                    let args = ["tray", "hide", "--until-login"].map(String::from);
                    self.start(args.into(), None);
                }
                other => eprintln!("mulebox-tray: no action {other}"),
            },
        }
        Ok(())
    }

    /// Runs what a click asks for; the menu says so if it does not go well.
    fn start(&self, args: Vec<String>, token: Option<String>) {
        let (mulebox, shared) = (self.mulebox.clone(), self.shared.clone());
        tokio::spawn(async move {
            if !mulebox.run(&args, token).await {
                shared.failed(format!("mulebox {}", args.join(" ")));
            }
        });
    }
}
