//! Notifications as a desktop gets them, over a private D-Bus connection.
#![allow(clippy::used_underscore_binding)] // the interface macro reads every argument

use std::collections::HashMap;
use std::os::unix::net::UnixStream;
use std::time::Duration;

use mulebox_tray::bus::notify;
use mulebox_tray::feed::{Notice, Said};
use mulebox_tray::menu::Action;
use mulebox_tray::shown::{Asked, Shared};
use tokio::sync::mpsc::{UnboundedReceiver, UnboundedSender, unbounded_channel};
use tokio::time::timeout;
use zbus::object_server::SignalEmitter;
use zbus::{Connection, Guid, OwnedVariant, connection::Builder, interface};

const PATH: &str = "/org/freedesktop/Notifications";

struct Desktop {
    got: UnboundedSender<(String, String, Vec<String>)>,
    last: u32,
    /// How many it refuses first.
    refuses: u32,
}

#[interface(name = "org.freedesktop.Notifications")]
impl Desktop {
    #[allow(clippy::unused_self)]
    fn get_capabilities(&self) -> Vec<String> {
        vec!["actions".into(), "body-markup".into()]
    }

    #[allow(clippy::too_many_arguments)]
    fn notify(
        &mut self,
        _app: String,
        _replaces: u32,
        _icon: String,
        summary: String,
        body: String,
        actions: Vec<String>,
        _hints: HashMap<String, OwnedVariant>,
        _lasts: i32,
    ) -> zbus::fdo::Result<u32> {
        if self.refuses > 0 {
            self.refuses -= 1;
            return Err(zbus::fdo::Error::Failed("not now".into()));
        }
        self.last += 1;
        self.got.send((summary, body, actions)).unwrap();
        Ok(self.last)
    }

    #[zbus(signal)]
    async fn action_invoked(to: &SignalEmitter<'_>, id: u32, key: &str) -> zbus::Result<()>;

    #[zbus(signal)]
    async fn activation_token(to: &SignalEmitter<'_>, id: u32, token: &str) -> zbus::Result<()>;

    #[zbus(signal)]
    async fn notification_closed(to: &SignalEmitter<'_>, id: u32, why: u32) -> zbus::Result<()>;
}

struct Desk {
    desktop: Connection,
    notices: UnboundedSender<Vec<Notice>>,
    got: UnboundedReceiver<(String, String, Vec<String>)>,
    asked: UnboundedReceiver<Asked>,
}

async fn desk(refuses: u32) -> Desk {
    let (ours, theirs) = UnixStream::pair().unwrap();
    let (sent, got) = unbounded_channel();
    let served = Desktop {
        got: sent,
        last: 0,
        refuses,
    };
    let desktop = Builder::unix_stream(theirs)
        .server(Guid::generate())
        .p2p()
        .serve_at(PATH, served)
        .build();
    let tray = Builder::unix_stream(ours).p2p().build();
    let (desktop, tray) = tokio::try_join!(desktop, tray).unwrap();
    let (ask, asked) = unbounded_channel();
    let (notices, new) = unbounded_channel();
    tokio::spawn(notify::serve(tray, Shared::new(ask), String::new(), new));
    Desk {
        desktop,
        notices,
        got,
        asked,
    }
}

fn notices(id: &str, run: &str) -> Vec<Notice> {
    let line = format!(
        r#"{{"state":"needs_you","notices":[{{"ids":["{id}"],"title":"example-app check failed",
        "text":"mulebox on <main>","run":{run},"seen_run":["seen","{id}"],
        "told_run":["told","{id}"]}}]}}"#
    );
    Said::read(&line).unwrap().notices
}

fn words(all: &[&str]) -> Vec<String> {
    all.iter().map(ToString::to_string).collect()
}

#[tokio::test]
async fn a_failure_is_told_once_and_a_click_opens_its_page() {
    let mut desk = desk(0).await;
    let new = notices("j-1", r#"["dashboard","open","--job","j-1"]"#);
    desk.notices.send(new.clone()).unwrap();
    desk.notices.send(new).unwrap(); // the feed's next line, before it heard of the first
    let (title, text, actions) = desk.got.recv().await.unwrap();
    assert_eq!(title, "example-app check failed");
    assert_eq!(text, "mulebox on &lt;main&gt;");
    assert_eq!(actions, ["default", "Open"]);
    let told = Asked::Opened(words(&["told", "j-1"]));
    assert_eq!(desk.asked.recv().await, Some(told));

    let to = SignalEmitter::new(&desk.desktop, PATH).unwrap();
    Desktop::activation_token(&to, 1, "token-1").await.unwrap();
    Desktop::action_invoked(&to, 1, "default").await.unwrap();
    Desktop::notification_closed(&to, 1, 2).await.unwrap(); // at once, as desktops do
    let run = Action::Run(words(&["dashboard", "open", "--job", "j-1"]));
    let clicked = Asked::Clicked(run, Some("token-1".into()));
    assert_eq!(desk.asked.recv().await, Some(clicked));
    let seen = Asked::Opened(words(&["seen", "j-1"]));
    assert_eq!(desk.asked.recv().await, Some(seen));
    let more = timeout(Duration::from_millis(200), desk.got.recv()).await;
    assert!(more.is_err(), "told twice");
}

#[tokio::test]
async fn what_can_open_nothing_offers_no_click() {
    let mut desk = desk(0).await;
    desk.notices.send(notices("j-2", "null")).unwrap();
    let (_, _, actions) = desk.got.recv().await.unwrap();
    assert_eq!(actions, Vec::<String>::new());
}

#[tokio::test]
async fn one_the_desktop_refused_is_tried_again() {
    let mut desk = desk(1).await;
    desk.notices.send(notices("j-3", "null")).unwrap();
    desk.notices.send(notices("j-3", "null")).unwrap();
    assert!(desk.got.recv().await.is_some());
    assert!(matches!(desk.asked.recv().await, Some(Asked::Opened(_))));
}
