/* The panel's rows, and its actions as small buttons in one line. A list a button opens is under the buttons, so
   nothing above it moves; the waiting jobs open under their own row the same way. Rows whose numbers did not change are changed in place. */
import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import Pango from 'gi://Pango';
import St from 'gi://St';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';

import {Hint} from './hint.js';

const LINE = 'waiting';   // the list of waiting jobs, which no button opens
const MIDDLE = Clutter.ActorAlign.CENTER;
// Colour says how a job does, and nothing else.
const COLOURS = {ring: 'moving', pie: 'moving', 'circle-check': 'passed', 'circle-x': 'failed'};
const colour = icon => COLOURS[icon] ?? COLOURS[(icon ?? '').split('-')[0]] ?? 'quiet';
const shape = rows => JSON.stringify(rows.map(r => [r.id, r.role, r.separator, shape(r.rows)]));

function token() {   // lets what a click opens come to the front
    const context = global.create_app_launch_context(global.get_current_time(), -1);
    const info = Gio.AppInfo.create_from_commandline('true', 'mulebox', Gio.AppInfoCreateFlags.SUPPORTS_STARTUP_NOTIFICATION);
    return context.get_startup_notify_id(info, []) ?? '';
}

export class Rows {
    constructor(menu, click) {
        this._menu = menu;
        this._click = click;
        this._shape = '';
        this._opened = null;     // the role of the button whose list is open, or LINE
        this._hint = new Hint();
        menu.box.add_style_class_name('mulebox-panel');
        menu.actor.add_style_class_name('mulebox-popup');
        this.paint();
    }

    destroy() {
        this._hint.destroy();
    }

    /* The light or the dark side, as the Shell's own menus have it. */
    paint() {
        const light = Main.getStyleVariant?.() === 'light';
        this._menu.box[light ? 'add_style_class_name' : 'remove_style_class_name']('mulebox-light');
    }

    close() {
        this._hint.hide();
        this._toggle(null);
    }

    /* What is drawn is no longer anyone's: the next rows are made anew. */
    forget() {
        this._shape = '';
    }

    draw(rows, picture) {
        this._picture = picture;
        const now = shape(rows);
        if (now !== this._shape) {
            this._shape = now;
            this._make(rows);
        }
        this._fill(rows);
    }

    _make(rows) {
        this._hint.hide();
        this._menu.removeAll();
        this._arrows = new Map();
        this._items = new Map();
        this._buttons = new Map();
        this._lists = new Map();
        const button = row => row.role && row.role !== 'history';
        const plain = rows.filter(row => !button(row)), acts = rows.filter(button);
        while (plain.at(-1)?.separator && plain.at(-2)?.separator) plain.pop();
        for (const row of plain) {
            this._menu.addMenuItem(this._item(row));
            if (row.rows.length) this._list(row, row.role || LINE);
        }
        if (acts.length) this._actions(plain, acts);
        if (!this._lists.has(this._opened)) this._opened = null;
        this._toggle(this._opened);
    }

    _list(row, name) {
        const list = new PopupMenu.PopupMenuSection();
        for (const under of row.rows) list.addMenuItem(this._item(under));
        this._menu.addMenuItem(list);
        this._lists.set(name, list);
    }

    _actions(plain, acts) {
        if (plain.length && !plain.at(-1).separator) this._menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
        const line = new PopupMenu.PopupBaseMenuItem({reactive: false, can_focus: false, style_class: 'mulebox-actions'});
        const box = new St.BoxLayout({x_expand: true, x_align: MIDDLE, style_class: 'mulebox-buttons'});
        for (const row of acts) box.add_child(this._button(row));
        line.add_child(box);
        this._menu.addMenuItem(line);
        for (const row of acts.filter(r => r.rows.length)) this._list(row, row.role);
    }

    _item(row) {
        if (row.separator) return new PopupMenu.PopupSeparatorMenuItem();
        const item = new PopupMenu.PopupBaseMenuItem({style_class: 'mulebox-row'});
        const label = (kind, more = {}) => new St.Label({style_class: `mulebox-${kind}`, y_align: MIDDLE, ...more});
        const parts = {
            item, name: label('name'), detail: label('detail', {x_expand: true}), said: label('said'),
            icon: new St.Icon({style_class: 'mulebox-icon', y_align: MIDDLE}),
        };
        parts.detail.clutter_text.ellipsize = Pango.EllipsizeMode.MIDDLE;
        if (row.rows.length) {   // it opens its list, and its menu stays
            parts.arrow = new St.Icon({style_class: 'mulebox-icon mulebox-quiet', icon_name: 'pan-end-symbolic', y_align: MIDDLE});
            const key = row.role || LINE;
            this._arrows.set(key, parts.arrow);
            item.activate = () => this._toggle(this._opened === key ? null : key);
        }
        for (const part of [parts.name, parts.arrow, parts.detail, parts.said, parts.icon]) if (part) item.add_child(part);
        item.connect('activate', () => this._click(row.id, token()));
        this._items.set(row.id, parts);
        return item;
    }

    _button(row) {
        const button = new St.Button({style_class: 'mulebox-button', can_focus: true, y_align: MIDDLE, child: new St.Icon({style_class: 'mulebox-icon'})});
        button.connect('clicked', () => {
            this._hint.hide();
            if (this._lists.has(row.role)) {
                this._toggle(this._opened === row.role ? null : row.role);
                return;
            }
            const what = token();
            if (row.role === 'board') this._menu.close();
            this._click(row.id, what);
        });
        // An open list says it better, and the hint would lie on it.
        this._hint.of(button, () => this._opened === row.role ? null : this._buttons.get(row.id)?.text);
        this._buttons.set(row.id, {button, role: row.role, text: row.text});
        return button;
    }

    _toggle(role) {
        this._opened = role;
        for (const [key, arrow] of this._arrows ?? [])
            arrow.icon_name = role === key ? 'pan-down-symbolic' : 'pan-end-symbolic';
        for (const [name, list] of this._lists ?? []) list.actor.visible = name === role;
        for (const {button, role: name} of this._buttons?.values() ?? []) {
            if (name === role) button.add_style_pseudo_class('checked');
            else button.remove_style_pseudo_class('checked');
        }
    }

    _fill(rows) {
        for (const row of rows) {
            const parts = this._items.get(row.id), act = this._buttons.get(row.id);
            if (act) {
                act.text = act.button.accessible_name = row.text;
                act.button.child.gicon = this._picture(row.icon);
                const works = row.enabled && (row.rows.length > 0 || row.role === 'board');
                act.button.opacity = works ? 255 : 110;   // still told why by its hint
            } else if (parts) {
                this._fillItem(parts, row);
            }
            this._fill(row.rows);
        }
    }

    _fillItem({item, name, detail, said, icon}, row) {
        const columns = row.name !== '';
        name.text = columns ? row.name : row.text;
        name.x_expand = !columns;
        name.clutter_text.line_wrap = !columns;   // a sentence is said whole, on as many lines as it needs
        name.clutter_text.ellipsize = columns ? Pango.EllipsizeMode.END : Pango.EllipsizeMode.NONE;
        detail.text = columns ? row.detail : '';
        detail.visible = columns;
        said.text = columns ? row.said : '';
        said.visible = said.text !== '';
        name[columns ? 'add_style_class_name' : 'remove_style_class_name']('mulebox-strong');
        icon.visible = Boolean(row.icon);
        if (row.icon) {
            icon.gicon = this._picture(row.icon);
            icon.style_class = `mulebox-icon mulebox-${colour(row.icon)}`;
        }
        item.accessible_name = row.text;
        item.setSensitive(row.enabled);
    }
}
