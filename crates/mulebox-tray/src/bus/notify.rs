//! Notifications, `org.freedesktop.Notifications`: each notice of the feed shown once, and a click
//! on it opens what it is about. A desktop with no such service is told so in the log alone; the
//! icon says the same facts.

use std::collections::{HashMap, HashSet};
use std::time::Duration;

use futures_util::StreamExt as _;
use tokio::sync::mpsc::UnboundedReceiver;
use zbus::Variant;
use zbus::{Connection, Message};

use crate::feed::{Notice, State};
use crate::icons;
use crate::shown::Shared;

/// The action a click on the notification itself gives back.
const CLICK: &str = "default";
const ANSWERS_WITHIN: Duration = Duration::from_secs(10);

#[zbus::proxy(
    interface = "org.freedesktop.Notifications",
    default_service = "org.freedesktop.Notifications",
    default_path = "/org/freedesktop/Notifications"
)]
trait Notifications {
    fn get_capabilities(&self) -> zbus::Result<Vec<String>>;

    #[allow(clippy::too_many_arguments)] // the desktop's own call
    fn notify(
        &self,
        app_name: &str,
        replaces_id: u32,
        app_icon: &str,
        summary: &str,
        body: &str,
        actions: &[&str],
        hints: HashMap<&str, Variant<'_>>,
        expire_timeout: i32,
    ) -> zbus::Result<u32>;
}

enum Event {
    Clicked(u32),
    Token(u32, String),
    Closed(u32),
    Other,
}

fn event(signal: &Message) -> Event {
    let (header, body) = (signal.header(), signal.body());
    let read = match header.member().map(zbus::names::MemberName::as_str) {
        Some("ActionInvoked") => body.deserialize::<(u32, String)>().map(|(id, key)| {
            if key == CLICK {
                Event::Clicked(id)
            } else {
                Event::Other
            }
        }),
        // Before the click it is for.
        Some("ActivationToken") => body
            .deserialize()
            .map(|(id, given)| Event::Token(id, given)),
        Some("NotificationClosed") => body
            .deserialize()
            .map(|(id, _): (_, u32)| Event::Closed(id)),
        _ => return Event::Other,
    };
    read.unwrap_or(Event::Other)
}

/// Names come from repositories: where the desktop reads markup, they are to stay text.
fn body(text: &str, markup: bool) -> String {
    if !markup {
        return text.to_owned();
    }
    text.replace('&', "&amp;")
        .replace('<', "&lt;")
        .replace('>', "&gt;")
}

/// Shows what `notices` brings until its sender goes.
pub async fn serve(
    bus: Connection,
    shared: Shared,
    icons_folder: String,
    notices: UnboundedReceiver<Vec<Notice>>,
) {
    if let Err(why) = work(&bus, &shared, &icons_folder, notices).await {
        eprintln!("mulebox-tray: no notifications: {why}");
    }
}

async fn work(
    bus: &Connection,
    shared: &Shared,
    icons_folder: &str,
    mut notices: UnboundedReceiver<Vec<Notice>>,
) -> zbus::Result<()> {
    let desktop = NotificationsProxy::new(bus).await?;
    // One stream for all of them, as a click is often followed at once by the close.
    let mut signals = desktop.inner().receive_all_signals().await?;
    let mut told: HashSet<String> = HashSet::new();
    let mut open: HashMap<u32, Notice> = HashMap::new();
    let mut token: Option<(u32, String)> = None;
    loop {
        tokio::select! {
            new = notices.recv() => {
                let Some(new) = new else { return Ok(()) };
                let icon = icon(shared, icons_folder);
                for notice in new {
                    // The feed says a notice again until it heard that it was told; one that
                    // holds a told id comes again a moment later, worded without it.
                    if notice.ids.iter().any(|id| told.contains(id)) {
                        continue;
                    }
                    let sent = tokio::time::timeout(ANSWERS_WITHIN, show(&desktop, &notice, &icon));
                    match sent.await {
                        Ok(Ok(id)) => {
                            told.extend(notice.ids.iter().cloned());
                            shared.tell(notice.told_run.clone());
                            open.insert(id, notice);
                        }
                        // Not told: the feed's next line, within a minute, tries again.
                        Ok(Err(why)) => eprintln!("mulebox-tray: not notified: {why}"),
                        Err(_) => {
                            told.extend(notice.ids); // it may still show it
                            eprintln!("mulebox-tray: the desktop took no notification");
                        }
                    }
                }
            }
            Some(signal) = signals.next() => match event(&signal) {
                Event::Token(id, given) => token = Some((id, given)),
                Event::Clicked(id) => {
                    let Some(notice) = open.remove(&id) else { continue };
                    let given = token.take().filter(|(of, _)| *of == id).map(|(_, given)| given);
                    if let Some(run) = notice.run {
                        shared.notice_clicked(run, given);
                        if let Some(seen) = notice.seen_run {
                            shared.tell(seen);
                        }
                    }
                }
                Event::Closed(id) => {
                    open.remove(&id);
                }
                Event::Other => {}
            },
        }
    }
}

/// The logo of now, as the file the notification shows.
fn icon(shared: &Shared, folder: &str) -> String {
    if folder.is_empty() {
        return String::new();
    }
    let name = icons::name(shared.now().logo, State::NeedsYou, false);
    format!("file://{folder}/{name}.svg")
}

async fn show(desktop: &NotificationsProxy<'_>, notice: &Notice, icon: &str) -> zbus::Result<u32> {
    let can = desktop.get_capabilities().await?;
    let text = body(&notice.text, can.iter().any(|c| c == "body-markup"));
    let actions: &[&str] = if notice.run.is_some() {
        &[CLICK, "Open"]
    } else {
        &[]
    };
    let hints = HashMap::new();
    desktop
        .notify("mulebox", 0, icon, &notice.title, &text, actions, hints, -1)
        .await
}

#[cfg(test)]
mod tests {
    use super::body;

    #[test]
    fn a_name_is_never_markup() {
        assert_eq!(body("a <b>&", true), "a &lt;b&gt;&amp;");
        assert_eq!(body("a <b>&", false), "a <b>&");
    }
}
