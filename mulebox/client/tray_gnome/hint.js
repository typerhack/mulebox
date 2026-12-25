/* A button's name, beside it while the pointer or the keyboard is on it: the Shell has no such thing of its own. */
import GLib from 'gi://GLib';
import St from 'gi://St';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';

const AFTER_MS = 350, GAP = 6;

export class Hint {
    constructor() {
        this._label = new St.Label({style_class: 'mulebox-hint', visible: false});
        Main.layoutManager.addTopChrome(this._label, {affectsInputRegion: false});
        this._timer = 0;
    }

    of(button, words) {
        const look = () => button.hover || button.has_key_focus() ? this._soon(button, words) : this.hide();
        button.connect('notify::hover', look);
        button.connect('key-focus-in', look);
        button.connect('key-focus-out', look);
    }

    _soon(button, words) {
        this.hide();
        this._timer = GLib.timeout_add(GLib.PRIORITY_DEFAULT, AFTER_MS, () => {
            this._timer = 0;
            const text = words();
            if (text && button.mapped) this._show(button, text);
            return GLib.SOURCE_REMOVE;
        });
    }

    _show(button, text) {
        this._label.text = text;
        this._label.show();
        const [x, y] = button.get_transformed_position(), [w, h] = button.get_transformed_size();
        const [, wide] = this._label.get_preferred_width(-1);
        const monitor = Main.layoutManager.findMonitorForActor(button) ?? Main.layoutManager.primaryMonitor;
        const left = Math.max(monitor.x + GAP, Math.min(x + (w - wide) / 2, monitor.x + monitor.width - wide - GAP));
        this._label.set_position(Math.round(left), Math.round(y + h + GAP));
        this._label.get_parent().set_child_above_sibling(this._label, null);
    }

    hide() {
        if (this._timer) GLib.source_remove(this._timer);
        this._timer = 0;
        this._label.hide();
    }

    destroy() {
        this.hide();
        Main.layoutManager.removeChrome(this._label);
        this._label.destroy();
    }
}
