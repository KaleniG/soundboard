// Lets Soundboard show GNOME's own on-screen display (the volume-key popup)
// when you change voice modes. Soundboard calls
//   org.gnome.Shell /io/github/kalenig/Soundboard/Osd
//   io.github.kalenig.Soundboard.Osd.Show(icon, label, level)
// level < 0 hides the level bar.
import Gio from 'gi://Gio';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const PATH = '/io/github/kalenig/Soundboard/Osd';
const XML = `
<node>
  <interface name="io.github.kalenig.Soundboard.Osd">
    <method name="Show">
      <arg type="s" direction="in" name="icon"/>
      <arg type="s" direction="in" name="label"/>
      <arg type="d" direction="in" name="level"/>
    </method>
  </interface>
</node>`;

export default class SoundboardOsd extends Extension {
    enable() {
        this._dbus = Gio.DBusExportedObject.wrapJSObject(XML, this);
        this._dbus.export(Gio.DBus.session, PATH);
    }

    disable() {
        this._dbus?.unexport();
        this._dbus = null;
    }

    Show(icon, label, level) {
        const gicon = Gio.Icon.new_for_string(icon || 'audio-input-microphone-symbolic');
        const value = level >= 0 ? level : null;
        const osd = Main.osdWindowManager;
        if (osd.showOne) // GNOME 46+: on the monitor you are using
            osd.showOne(global.display.get_current_monitor(), gicon, label, value, 1);
        else
            osd.show(global.display.get_current_monitor(), gicon, label, value, 1);
    }
}
