/* mulebox's panel in GNOME's top bar (docs/design.md, mulebox in the desktop's bar). It decides nothing: the
   program `mulebox-tray` says what to show (Show) and does what a click asks (Click). Owning the name PANEL tells
   that program the panel is here; when it is not, whyever, the program puts its icon and menu in the tray instead. */
import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import St from 'gi://St';

import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';

import {Rows} from './rows.js';

const PANEL = 'io.github.typerhack.mulebox.Panel';
const TRAY = 'io.github.typerhack.mulebox.Tray';
const PATH = '/io/github/typerhack/mulebox/Panel';
const FACE = 'io.github.typerhack.mulebox.Panel1';

export default class Mulebox extends Extension {
    enable() {
        this._cancel = new Gio.Cancellable();
        this._owner = null;    // the program now, by its own bus name: a click is never for the one after it
        this._asked = 0;       // counts the asks for what to show, as only the last answer counts
        this._broken = false;  // it could not draw, so the icon has its plain menu until the next login
        this._button = new PanelMenu.Button(0.5, 'mulebox');
        this._button.visible = false;   // until the program says what to show
        const box = new St.BoxLayout();
        this._icon = new St.Icon({style_class: 'system-status-icon'});
        this._label = new St.Label({style_class: 'mulebox-count', visible: false, y_align: Clutter.ActorAlign.CENTER});
        box.add_child(this._icon);
        box.add_child(this._label);
        this._button.add_child(box);
        this._rows = new Rows(this._button.menu, (id, token) => this._call('Click', new GLib.Variant('(is)', [id, token])));
        this._button.menu.connect('open-state-changed', (_menu, open) => {
            this._call(open ? 'Opened' : 'Closed');
            if (!open) this._rows?.close();
        });
        this._scheme = St.Settings.get().connect('notify::color-scheme', () => this._rows.paint());
        Main.panel.addToStatusArea(this.uuid, this._button);

        this._bus = Gio.DBus.session;
        this._changed = this._bus.signal_subscribe(TRAY, FACE, 'Changed', PATH, null, Gio.DBusSignalFlags.NONE, () => this._show());
        this._watch = this._bus.watch_name(TRAY, Gio.BusNameWatcherFlags.NONE, (_bus, _name, owner) => {
            this._gone();
            this._owner = owner;
            this._show();
        }, () => this._gone());
        this._own();
    }

    disable() {
        this._cancel.cancel();
        this._disown();
        this._bus.unwatch_name(this._watch);
        this._bus.signal_unsubscribe(this._changed);
        St.Settings.get().disconnect(this._scheme);
        this._rows.destroy();
        this._button.destroy();
        this._rows = this._button = this._icon = this._label = this._bus = this._cancel = null;
    }

    _own() {
        this._owned = this._bus.own_name(PANEL, Gio.BusNameOwnerFlags.NONE, null, null);
    }

    _disown() {
        if (this._owned) this._bus.unown_name(this._owned);
        this._owned = 0;
    }

    _gone() {
        this._owner = null;
        this._asked++;
        this._rows.forget();
        this._button.menu.close();
        this._button.visible = false;
    }

    _call(method, args = null, done = null) {
        const {_cancel: cancel, _bus: bus, _owner: owner} = this;
        if (!owner) return;
        bus.call(owner, PATH, FACE, method, args, null, Gio.DBusCallFlags.NO_AUTO_START, -1, cancel, (_bus, result) => {
            let answer;
            try {
                answer = bus.call_finish(result);
            } catch (why) {
                // An older program has no panel to speak to, and keeps its own icon.
                if (!cancel.is_cancelled()) console.debug(`mulebox: ${method}: ${why.message}`);
                return;
            }
            if (done && !cancel.is_cancelled()) done(answer);
        });
    }

    _show() {
        if (this._broken) return;
        const asked = ++this._asked;
        this._call('Show', null, answer => {
            if (asked !== this._asked) return;
            try {
                this._draw(JSON.parse(answer.deepUnpack()[0]));
            } catch (why) {   // a panel that cannot draw is worse than the menu it stands for
                console.error('mulebox: the panel gives way to the tray icon:', why);
                this._broken = true;
                this._gone();
                this._disown();
            }
        });
    }

    _draw(said) {
        const file = name => Gio.icon_new_for_string(`${said.icons}/${name}.svg`);
        this._icon.gicon = file(said.icon);
        this._label.text = said.label;
        this._label.visible = said.label !== '';
        this._button.accessible_name = `mulebox: ${said.words}`;
        this._rows.draw(said.rows, name => file(`mulebox-row-${name}-symbolic`));
        this._button.visible = said.rows.length > 0;
    }
}
