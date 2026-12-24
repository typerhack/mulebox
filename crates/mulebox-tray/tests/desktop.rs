//! The icon and its menu as a desktop sees them, over a private D-Bus connection.

use std::collections::HashMap;
use std::os::unix::net::UnixStream;

use mulebox_tray::bus::{ITEM_PATH, MENU_PATH, Served};
use mulebox_tray::feed::Said;
use mulebox_tray::menu::Action;
use mulebox_tray::shown::{Asked, Shared};
use tokio::sync::mpsc::{UnboundedReceiver, unbounded_channel};
use zbus::{Connection, Guid, OwnedVariant, connection::Builder};

const ITEM: &str = "org.kde.StatusNotifierItem";
const MENU: &str = "com.canonical.dbusmenu";
type Props = HashMap<String, OwnedVariant>;
type Layout = (i32, Props, Vec<OwnedVariant>);

struct Desk {
    desktop: Connection,
    _tray: Connection,
    served: Served,
    shared: Shared,
    asked: UnboundedReceiver<Asked>,
}

fn said(state: &str, rows: &str) -> Said {
    Said::read(&format!(r#"{{"state":"{state}","menu":[{rows}]}}"#)).unwrap()
}

const JOB: &str = r#"{"kind":"row","icon":"play","text":"example_app check","enabled":true,
    "run":["dashboard","open","--job","j-7f3a"]}"#;
const HIDE: &str = r#"{"kind":"row","icon":"eye-off","text":"Hide the icon","enabled":true,"rows":[
    {"kind":"row","text":"For good","enabled":true,"tray":"hide"}]}"#;

async fn desk() -> Desk {
    let (ours, theirs) = UnixStream::pair().unwrap();
    let guid = Guid::generate();
    let tray = Builder::unix_stream(ours).server(guid).p2p().build();
    let desktop = Builder::unix_stream(theirs).p2p().build();
    let (tray, desktop) = tokio::try_join!(tray, desktop).unwrap();
    let (ask, asked) = unbounded_channel();
    let shared = Shared::new(ask);
    let served = Served::at(&tray, &shared, "/icons").await.unwrap();
    Desk {
        desktop,
        _tray: tray,
        served,
        shared,
        asked,
    }
}

impl Desk {
    async fn call<B, R>(&self, method: &str, body: &B) -> zbus::Result<R>
    where
        B: serde::Serialize + zbus::DynamicType,
        R: for<'d> serde::Deserialize<'d> + zbus::Type,
    {
        let answer = self
            .desktop
            .call_method(None::<&str>, MENU_PATH, Some(MENU), method, body)
            .await?;
        answer.body().deserialize()
    }

    async fn layout(&self) -> (u32, Layout) {
        self.call("GetLayout", &(0, -1, Vec::<&str>::new()))
            .await
            .unwrap()
    }

    async fn property(&self, name: &str) -> OwnedVariant {
        let answer = self
            .desktop
            .call_method(
                None::<&str>,
                ITEM_PATH,
                Some("org.freedesktop.DBus.Properties"),
                "Get",
                &(ITEM, name),
            )
            .await
            .unwrap();
        answer.body().deserialize().unwrap()
    }
}

fn child(row: &OwnedVariant) -> Layout {
    let fields = zbus::Structure::try_from(row.clone())
        .unwrap()
        .into_fields();
    let mut fields = fields.into_iter().map(|f| f.try_into_owned().unwrap());
    (
        fields.next().unwrap().try_into().unwrap(),
        fields.next().unwrap().try_into().unwrap(),
        fields.next().unwrap().try_into().unwrap(),
    )
}

fn text(props: &Props, name: &str) -> Option<String> {
    props.get(name)?.clone().try_into().ok()
}

#[tokio::test]
async fn the_rows_are_drawn_and_a_click_gives_back_their_arguments() {
    let mut desk = desk().await;
    let head = r#"{"kind":"head","text":"1 running","enabled":false}"#;
    let line = r#"{"kind":"separator"}"#;
    let _ = desk
        .shared
        .show(&said("running", &[head, JOB, line, HIDE].join(",")));
    let (_, (root, props, rows)) = desk.layout().await;
    assert_eq!((root, rows.len()), (0, 4));
    assert_eq!(text(&props, "children-display").unwrap(), "submenu");

    let rows: Vec<Layout> = rows.iter().map(child).collect();
    assert_eq!(rows[0].1["enabled"], false.into());
    let (job, props, _) = &rows[1];
    assert_eq!(text(props, "label").unwrap(), "example__app check"); // `_` marks a shortcut
    assert!(props.contains_key("icon-data") && !props.contains_key("enabled"));
    assert_eq!(text(&rows[2].1, "type").unwrap(), "separator");
    let (_, props, under) = &rows[3];
    assert_eq!(text(props, "children-display").unwrap(), "submenu");
    let (hide, _, _) = child(&under[0]);

    let nothing = OwnedVariant::from(0_i32);
    let () = desk
        .call("Event", &(*job, "clicked", &nothing, 0_u32))
        .await
        .unwrap();
    let run = ["dashboard", "open", "--job", "j-7f3a"].map(String::from);
    let clicked = Asked::Clicked(Action::Run(run.into()), None);
    assert_eq!(desk.asked.recv().await, Some(clicked));

    let unknown: Vec<i32> = desk
        .call(
            "EventGroup",
            &(vec![
                (hide, "clicked", &nothing, 0_u32),
                (999, "clicked", &nothing, 0),
            ],),
        )
        .await
        .unwrap();
    assert_eq!(unknown, [999]);
    let clicked = Asked::Clicked(Action::Own("hide".into()), None);
    assert_eq!(desk.asked.recv().await, Some(clicked));
}

#[tokio::test]
async fn what_it_does_not_know_is_a_plain_greyed_row() {
    let desk = desk().await;
    let icon = r#"{"kind":"row","icon":"sparkles","text":"new icon","enabled":true,"run":["x"]}"#;
    let kind = r#"{"kind":"meter","text":"new kind","enabled":true,"run":["x"]}"#;
    let _ = desk.shared.show(&said("idle", &[icon, kind].join(",")));
    for row in &desk.layout().await.1.2 {
        let (_, props, _) = child(row);
        assert_eq!(props["enabled"], false.into());
        assert!(!props.contains_key("icon-data"));
    }
}

#[tokio::test]
async fn opening_the_menu_is_told_and_a_missing_row_is_an_error() {
    let mut desk = desk().await;
    let _ = desk.shared.show(&said("idle", JOB)); // nothing unseen: nothing to run
    let new_rows: bool = desk.call("AboutToShow", &0_i32).await.unwrap();
    assert!(!new_rows && desk.asked.try_recv().is_err());
    let seen = ["status", "--bar", "--seen", "j-1,j-2"].map(String::from);
    let _ = desk.shared.show(&Said {
        seen_run: Some(seen.clone().into()),
        ..said("idle", JOB)
    });
    let _: bool = desk.call("AboutToShow", &0_i32).await.unwrap();
    assert_eq!(desk.asked.recv().await, Some(Asked::Opened(seen.into())));
    assert!(desk.call::<_, bool>("AboutToShow", &42_i32).await.is_err());
    let layout: zbus::Result<(u32, Layout)> =
        desk.call("GetLayout", &(42, -1, Vec::<&str>::new())).await;
    assert!(layout.is_err());
}

#[tokio::test]
async fn the_icon_follows_the_state_and_a_left_click_is_the_menus() {
    let desk = desk().await;
    for (state, name) in [
        ("idle", "mulebox-idle-symbolic"),
        ("running", "mulebox-running-symbolic"),
        ("needs_you", "mulebox-needs-you-symbolic"),
        ("unreachable", "mulebox-unreachable-symbolic"),
    ] {
        let changes = desk.shared.show(&said(state, ""));
        desk.served.tell(&changes).await.unwrap();
        assert_eq!(
            desk.property("IconName").await,
            zbus::Str::from(name).into()
        );
    }
    assert_eq!(desk.property("ItemIsMenu").await, true.into());
    let click: zbus::Result<_> = desk
        .desktop
        .call_method(None::<&str>, ITEM_PATH, Some(ITEM), "Activate", &(0, 0))
        .await;
    let why = click.unwrap_err().to_string();
    assert!(why.contains("UnknownMethod"), "{why}"); // so the desktop opens the menu
}
