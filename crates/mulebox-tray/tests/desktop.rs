//! The icon and its menu as a desktop sees them, over a private D-Bus connection.

use std::collections::HashMap;
use std::os::unix::net::UnixStream;

use futures_util::StreamExt as _;
use mulebox_tray::bus::{ITEM_PATH, MENU_PATH, Served, panel::PANEL_PATH};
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

const JOB: &str = r#"{"kind":"row","icon":"pause","text":"example_app check","enabled":true,
    "run":["dashboard","open","--job","j-7f3a"]}"#;
const HIDE: &str = r#"{"kind":"row","text":"Hide the icon","enabled":true,"rows":[
    {"kind":"row","text":"For good","enabled":true,"tray":"hide"}]}"#;

async fn desk() -> Desk {
    let (ours, theirs) = UnixStream::pair().unwrap();
    let guid = Guid::generate();
    let tray = Builder::unix_stream(ours).server(guid).p2p().build();
    let desktop = Builder::unix_stream(theirs).p2p().build();
    let (tray, desktop) = tokio::try_join!(tray, desktop).unwrap();
    let (ask, asked) = unbounded_channel();
    let shared = Shared::new(ask);
    let mut served = Served::at(&tray, &shared, "/icons").await.unwrap();
    served.put_icon(tray.clone()).await.unwrap();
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
    // Ubuntu's extension asks this as it finds the icon, before anybody opened the menu.
    let _: bool = desk.call("AboutToShow", &0_i32).await.unwrap();
    assert!(desk.asked.try_recv().is_err());
    let event = (0_i32, "opened", zbus::Variant::from(0_i32), 0_u32);
    let () = desk.call("Event", &event).await.unwrap();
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
        ("idle", "mulebox-e-idle-symbolic"),
        ("running", "mulebox-e-running-symbolic"),
        ("needs_you", "mulebox-e-needs-you-symbolic"),
        ("unreachable", "mulebox-e-unreachable-symbolic"),
    ] {
        let changes = desk.shared.show(&said(state, ""));
        desk.served.tell(&changes).await.unwrap();
        assert_eq!(
            desk.property("IconName").await,
            zbus::Str::from(name).into()
        );
    }
    let picked = Said::read(r#"{"state":"unreachable","logo":"a"}"#).unwrap();
    assert!(desk.shared.show(&picked).icon); // another logo, the same state
    let name = zbus::Str::from("mulebox-a-unreachable-symbolic");
    assert_eq!(desk.property("IconName").await, name.into());
    assert_eq!(desk.property("ItemIsMenu").await, true.into());
    let click: zbus::Result<_> = desk
        .desktop
        .call_method(None::<&str>, ITEM_PATH, Some(ITEM), "Activate", &(0, 0))
        .await;
    let why = click.unwrap_err().to_string();
    assert!(why.contains("UnknownMethod"), "{why}"); // so the desktop opens the menu
}

#[tokio::test]
async fn the_number_beside_the_icon_is_told_as_it_changes() {
    let desk = desk().await;
    let mut signals = zbus::MessageStream::from(&desk.desktop);
    let two = Said::read(r#"{"state":"running","label":"2","title":"2 running"}"#).unwrap();
    let changes = desk.shared.show(&two);
    assert!(changes.label);
    desk.served.tell(&changes).await.unwrap();
    let told = loop {
        let one = signals.next().await.unwrap().unwrap();
        if one
            .header()
            .member()
            .is_some_and(|m| m == "XAyatanaNewLabel")
        {
            break one;
        }
    };
    let (label, guide): (String, String) = told.body().deserialize().unwrap();
    assert_eq!((label.as_str(), guide.as_str()), ("2", "9+"));
    let shown = desk.property("XAyatanaLabel").await;
    assert_eq!(shown, zbus::Str::from("2").into());
    let _ = desk.shared.show(&said("needs_you", ""));
    assert_eq!(
        desk.property("XAyatanaLabel").await,
        zbus::Str::from("").into()
    );
}

#[tokio::test]
async fn an_open_menu_keeps_each_row_its_jobs_and_a_gone_one_does_nothing() {
    let mut desk = desk().await;
    let menu = |ids: &[&str]| {
        let row = |id: &&str| {
            format!(
                r#"{{"kind":"row","text":"Cancel {id}","enabled":true,"gone":"{id} ended",
                    "run":["cancel","{id}","--bar"]}}"#
            )
        };
        let jobs: Vec<String> = ids
            .iter()
            .map(|id| format!(r#"{{"job_id":"{id}"}}"#))
            .collect();
        let rows: Vec<String> = ids.iter().map(row).collect();
        let line = format!(
            r#"{{"state":"running","running":[{}],"menu":[{}]}}"#,
            jobs.join(","),
            rows.join(",")
        );
        Said::read(&line).unwrap()
    };
    let nothing = OwnedVariant::from(0_i32);
    let _ = desk.shared.show(&menu(&["a", "b"]));
    let (_, (_, _, rows)) = desk.layout().await;
    let drawn: Vec<i32> = rows.iter().map(|row| child(row).0).collect();
    let event = |id: i32, what: &'static str| (id, what, nothing.clone(), 0_u32);
    let () = desk.call("Event", &event(0, "opened")).await.unwrap();

    let _ = desk.shared.show(&menu(&["b", "c"])); // a ended while the menu is open
    let (_, (_, _, rows)) = desk.layout().await;
    let now: Vec<Layout> = rows.iter().map(child).collect();
    assert_eq!(text(&now[0].1, "label").unwrap(), "a ended");
    assert_eq!(now[0].1["enabled"], false.into());
    assert_eq!([now[0].0, now[1].0], drawn[..]);
    let () = desk
        .call("Event", &event(drawn[0], "clicked"))
        .await
        .unwrap();
    assert_eq!(desk.asked.recv().await, Some(Asked::Stale));
    let () = desk
        .call("Event", &event(drawn[1], "clicked"))
        .await
        .unwrap();
    let run = ["cancel", "b", "--bar"].map(String::from);
    let clicked = Asked::Clicked(Action::Run(run.into()), None);
    assert_eq!(desk.asked.recv().await, Some(clicked));

    let () = desk.call("Event", &event(0, "closed")).await.unwrap();
    assert_eq!(desk.asked.recv().await, Some(Asked::Closed));
    let _ = desk.shared.show(&menu(&["b", "c"]));
    let (_, (_, _, rows)) = desk.layout().await;
    let texts: Vec<_> = rows
        .iter()
        .map(|row| text(&child(row).1, "label").unwrap())
        .collect();
    assert_eq!(texts, ["Cancel b", "Cancel c"]);
}

#[tokio::test]
async fn the_panel_gets_the_rows_in_columns_and_its_clicks_are_the_menus() {
    let mut desk = desk().await;
    let mut signals = zbus::MessageStream::from(&desk.desktop);
    let row = r#"{"kind":"row","icon":"ring-3","text":"check on main, 5m left","name":"check",
        "detail":"main","said":"5m left","enabled":true,"run":["dashboard","open"]}"#;
    let more = r#"{"kind":"row","text":"More","role":"more","enabled":true,"rows":[
        {"kind":"row","text":"For good","enabled":true,"tray":"hide"}]}"#;
    let changes = desk.shared.show(&said("running", &[row, more].join(",")));
    desk.served.tell(&changes).await.unwrap();
    while signals
        .next()
        .await
        .unwrap()
        .unwrap()
        .header()
        .member()
        .is_none_or(|m| m != "Changed")
    {}
    let call = |method: &'static str| {
        let to = Some("io.github.typerhack.mulebox.Panel1");
        desk.desktop
            .call_method(None::<&str>, PANEL_PATH, to, method, &())
    };
    let answer = call("Show").await.unwrap();
    let shown: String = answer.body().deserialize().unwrap();
    let shown: serde_json::Value = serde_json::from_str(&shown).unwrap();
    assert_eq!(shown["icon"], "mulebox-e-running-symbolic");
    let first = &shown["rows"][0];
    let words = ["name", "detail", "said", "icon"].map(|key| first[key].as_str().unwrap());
    assert_eq!(words, ["check", "main", "5m left", "ring-3"]);
    assert_eq!(shown["rows"][1]["role"], "more");
    let hide = i32::try_from(shown["rows"][1]["rows"][0]["id"].as_i64().unwrap()).unwrap();
    let to = Some("io.github.typerhack.mulebox.Panel1");
    let body = (hide, "a-token");
    desk.desktop
        .call_method(None::<&str>, PANEL_PATH, to, "Click", &body)
        .await
        .unwrap();
    let clicked = Asked::Clicked(Action::Own("hide".into()), Some("a-token".into()));
    assert_eq!(desk.asked.recv().await, Some(clicked));
}
