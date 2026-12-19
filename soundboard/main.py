import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

from . import APP_ID, __version__  # noqa: E402
from .dialogs import PreferencesDialog  # noqa: E402
from .keybindings import Keybindings  # noqa: E402
from .library import Library  # noqa: E402
from .player import Player  # noqa: E402
from .settings import Settings, apply_autostart  # noqa: E402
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
"""


class Application(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self._background_hold = False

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
        self.keybindings = Keybindings(self)

        play = Gio.SimpleAction.new("play", GLib.VariantType.new("s"))
        play.connect("activate", self._play)
        self.add_action(play)
        for name, callback, accels in (
            ("stop-all", lambda *_: self.player.stop_all(), []),
            ("preferences", self._preferences, ["<Control>comma"]),
            ("about", self._about, []),
            ("quit", lambda *_: self.quit(), ["<Control>q"]),
        ):
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", callback)
            self.add_action(action)
            if accels:
                self.set_accels_for_action(f"app.{name}", accels)
        self.set_accels_for_action("win.add-sounds", ["<Control>o"])
        self.set_accels_for_action("win.new-folder", ["<Control><Shift>n"])
        self.set_accels_for_action("window.close", ["<Control>w"])

        # keep the app alive while a sound plays, even with no window
        self.player.connect("started", lambda *_: self.hold())
        self.player.connect("stopped", lambda *_: self.release())
        self.library.connect("changed", lambda *_: self.keybindings.sync())
        self.settings.connect("changed", self._on_setting)

        self._update_background()
        self.keybindings.sync()
        apply_autostart(self.settings.get("autostart"))

    def do_activate(self):
        windows = self.get_windows()
        window = windows[0] if windows else Window(self)
        window.present()

    def do_shutdown(self):
        self.player.stop_all()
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
        elif key == "stop_shortcut":
            self.keybindings.sync()
        elif key == "autostart":
            apply_autostart(self.settings.get(key))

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
