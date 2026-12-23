import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

from . import APP_ID, __version__  # noqa: E402
from .dialogs import PreferencesDialog  # noqa: E402
from .keybindings import Keybindings  # noqa: E402
from .library import Library  # noqa: E402
from .osd import Osd  # noqa: E402
from .player import Player  # noqa: E402
from .settings import Settings, apply_autostart  # noqa: E402
from .tray import Tray  # noqa: E402
from .voice import MODES_BY_ID, VoiceEngine  # noqa: E402
from .window import Window  # noqa: E402

# Only libadwaita's colour variables, so it follows the accent colour and dark style.
CSS = """
.sound-tile {
  min-height: 84px;
  min-width: 136px;
  padding: 14px 18px;
}
.sound-tile.playing {
  background-color: color-mix(in srgb, var(--accent-bg-color) 22%, var(--card-bg-color));
  box-shadow: inset 0 0 0 2px var(--accent-color);
}
.tile-shortcut {
  opacity: 0.8;
}
.tile-menu {
  margin: 4px;
  min-width: 26px;
  min-height: 26px;
  padding: 0;
  opacity: 0.55;
}
.sound-tile-box:hover .tile-menu,
.tile-menu:checked {
  opacity: 1;
}
.tile-progress {
  margin: 0 14px 7px 14px;
}
.tile-progress trough,
.tile-progress progress {
  min-height: 3px;
}
flowbox.sound-grid > flowboxchild {
  padding: 0;
  background: none;
}
.drop-hint {
  padding: 22px;
  border-radius: 12px;
  border: 2px dashed color-mix(in srgb, currentColor 18%, transparent);
}
.folder-section:drop(active) {
  border-radius: 14px;
}
.voice-bar {
  padding: 6px 4px;
}
"""


class Application(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self._background_hold = False
        self.tray = None
        self._tray_source = 0

    def do_startup(self):
        Adw.Application.do_startup(self)
        GLib.set_application_name("Soundboard")
        provider = Gtk.CssProvider()
        provider.load_from_string(CSS)
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        self.settings = Settings()
        self.library = Library(self.settings.library_path)
        self.player = Player(self.settings)
        self.voice = VoiceEngine(self.settings)
        self.osd = Osd()
        self.keybindings = Keybindings(self)

        for name, callback in (("play", self._play),
                               ("voice-mode", lambda _a, p: self.voice.set_mode(p.get_string()))):
            action = Gio.SimpleAction.new(name, GLib.VariantType.new("s"))
            action.connect("activate", callback)
            self.add_action(action)
        for name, callback, accels in (
            ("stop-all", lambda *_: self.player.stop_all(), []),
            ("voice-next", lambda *_: self.voice.step_mode(1), []),
            ("voice-prev", lambda *_: self.voice.step_mode(-1), []),
            ("noise-toggle", lambda *_: self.settings.set(
                "noise_reduction", not self.settings.get("noise_reduction")), []),
            ("preferences", self._preferences, ["<Control>comma"]),
            ("about", self._about, []),
            ("quit", lambda *_: self.quit(), ["<Control>q"]),
        ):
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", callback)
            self.add_action(action)
            if accels:
                self.set_accels_for_action(f"app.{name}", accels)
        # "Start at Login" in the main menu, the same setting as in Preferences
        self.autostart_action = Gio.SimpleAction.new_stateful(
            "autostart", None, GLib.Variant.new_boolean(self.settings.get("autostart")))
        self.autostart_action.connect("change-state",
                                      lambda _a, value: self.settings.set("autostart", value.get_boolean()))
        self.add_action(self.autostart_action)
        self.set_accels_for_action("win.add-sounds", ["<Control>o"])
        self.set_accels_for_action("win.new-folder", ["<Control><Shift>n"])
        self.set_accels_for_action("window.close", ["<Control>w"])

        # keep the app alive while a sound plays, even with no window
        self.player.connect("started", lambda *_: self.hold())
        self.player.connect("stopped", lambda *_: self.release())
        self._voice_hold = False
        self.voice.connect("state-changed", self._on_voice_state)
        self.library.connect("changed", lambda *_: self.keybindings.sync())
        self.settings.connect("changed", self._on_setting)

        try:
            self.tray = Tray(APP_ID, "Soundboard", self.activate)
        except GLib.Error:
            pass  # no session bus: no icon
        for source, signal in ((self.player, "started"), (self.player, "stopped"),
                               (self.voice, "state-changed"), (self.voice.graph, "changed"),
                               (self.settings, "changed")):
            source.connect(signal, self._queue_tray)
        self._sync_tray()

        self._update_background()
        self.keybindings.sync()
        apply_autostart(self.settings.get("autostart"))

    def do_activate(self):
        windows = self.get_windows()
        window = windows[0] if windows else Window(self)
        window.present()

    def do_shutdown(self):
        self.player.stop_all()
        self.voice.shutdown()
        Adw.Application.do_shutdown(self)

    def _play(self, _action, param):
        clip = self.library.get(param.get_string())
        if clip:
            self.player.play(clip)

    def _on_setting(self, _settings, key):
        if key == "library":
            self.library.set_root(self.settings.library_path)
        elif key == "background":
            self._update_background()
        elif key in ("stop_shortcut", "voice_shortcuts", "voice_next_shortcut",
                     "voice_prev_shortcut", "noise_shortcut"):
            self.keybindings.sync()
        elif key == "autostart":
            apply_autostart(self.settings.get(key))
            self.autostart_action.set_state(GLib.Variant.new_boolean(self.settings.get(key)))
        elif key == "voice_mode":
            mode = self.voice.mode
            self.show_osd(mode.name)
        elif key == "noise_reduction":
            on = self.settings.get(key)
            self.show_osd("Noise Reduction " + ("On" if on else "Off"),
                          "microphone-sensitivity-high-symbolic" if on else "microphone-sensitivity-muted-symbolic")

    def show_osd(self, label, icon="audio-input-microphone-symbolic"):
        if self.settings.get("voice_osd"):
            self.osd.show(label, icon)

    def _on_voice_state(self, *_):
        # keep running while your voice goes through us, even with no window
        if self.voice.running != self._voice_hold:
            self._voice_hold = self.voice.running
            (self.hold if self._voice_hold else self.release)()

    # ---- top bar icon ------------------------------------------------------
    def _queue_tray(self, *_):
        # restarting a sound or changing the voice mode stops and starts at once:
        # wait until that is over, so the icon doesn't flicker
        if self.tray and not self._tray_source:
            self._tray_source = GLib.idle_add(self._sync_tray)

    def _sync_tray(self):
        self._tray_source = 0
        if not self.tray:
            return GLib.SOURCE_REMOVE
        playing, voice = self.player.playing, self.voice
        if voice.running and voice.graph.listeners:
            status = f"Live: {voice.mode.name} Voice"
        elif voice.running:
            status = "Testing Your Voice"
        elif playing:
            status = "Playing Sounds"
        else:
            status = "Ready"
        active = playing or voice.running
        visible = active or self.settings.get("tray") != "active"
        self.tray.set_state(APP_ID + ("-live-symbolic" if active else "-symbolic"),
                            "Active" if visible else "Passive", status)
        self.tray.set_menu([
            (status, False, None),
            None,
            ("Stop All Sounds", playing, self.player.stop_all),
            ("Open Soundboard", True, self.activate),
            ("Quit", True, self.quit),
        ])
        return GLib.SOURCE_REMOVE

    # ---- shortcuts ---------------------------------------------------------
    SHORTCUT_SETTINGS = {
        "stop_shortcut": "Stop All Sounds",
        "voice_next_shortcut": "Next Voice Mode",
        "voice_prev_shortcut": "Previous Voice Mode",
        "noise_shortcut": "Toggle Noise Reduction",
    }

    def claim_shortcut(self, accel):
        """Takes accel away from whatever has it. Returns that thing's name, if any."""
        if not accel:
            return None
        previous = None
        for clip in self.library.clips.values():
            if clip.shortcut == accel:
                previous = clip.name
        self.library.clear_shortcut_everywhere(accel)
        for key, name in self.SHORTCUT_SETTINGS.items():
            if self.settings.get(key) == accel:
                self.settings.set(key, "")
                previous = name
        shortcuts = self.settings.get("voice_shortcuts")
        for mode_id, value in list(shortcuts.items()):
            if value == accel:
                del shortcuts[mode_id]
                mode = MODES_BY_ID.get(mode_id)
                previous = f"{mode.name} Voice" if mode else previous
        self.settings.set("voice_shortcuts", shortcuts)
        return previous

    def set_voice_shortcut(self, mode_id, accel):
        if self.settings.get("voice_shortcuts").get(mode_id, "") == accel:
            return None
        previous = self.claim_shortcut(accel)
        shortcuts = self.settings.get("voice_shortcuts")
        if accel:
            shortcuts[mode_id] = accel
        else:
            shortcuts.pop(mode_id, None)
        self.settings.set("voice_shortcuts", shortcuts)
        return previous

    def set_setting_shortcut(self, key, accel):
        if self.settings.get(key) == accel:
            return None
        previous = self.claim_shortcut(accel)
        self.settings.set(key, accel)
        return previous

    def set_sound_shortcut(self, clip_id, accel):
        clip = self.library.get(clip_id)
        if not clip or clip.shortcut == accel:
            return None
        previous = self.claim_shortcut(accel)
        self.library.set_shortcut(clip_id, accel)
        return previous

    def _update_background(self):
        wanted = self.settings.get("background")
        if wanted and not self._background_hold:
            self.hold()
        elif not wanted and self._background_hold:
            self.release()
        self._background_hold = wanted

    def _preferences(self, *_):
        parent = self.get_active_window()
        PreferencesDialog(self, parent).present(parent)

    def _about(self, *_):
        Adw.AboutDialog(
            application_name="Soundboard",
            application_icon=APP_ID,
            version=__version__,
            developer_name="KaleniG",
            developers=["KaleniG"],
            comments="Play sounds into your microphone.\n"
                     "Pick “Soundboard Microphone” as the input in your voice chat app.",
            license_type=Gtk.License.MIT_X11,
        ).present(self.get_active_window())


def main():
    return Application().run(sys.argv)


if __name__ == "__main__":
    sys.exit(main())
