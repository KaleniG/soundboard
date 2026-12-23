"""Global shortcuts, done as GNOME custom keyboard shortcuts.

GNOME runs `soundboard-ctl play <id>` when the key is pressed, which asks the
running app (or starts it over D-Bus) to play the sound. That works on Wayland,
in games and while the window is closed. Our entries live under
.../custom-keybindings/soundboard-*/ and show up in Settings > Keyboard.

Written with the dconf tool so a removed shortcut's whole entry goes away,
and any stray soundboard-* entry is cleaned up on the next sync.
"""

import subprocess

from gi.repository import Gio, GLib

from .voice import MODES

MEDIA_KEYS = "org.gnome.settings-daemon.plugins.media-keys"
DIR = "/org/gnome/settings-daemon/plugins/media-keys/"
SUBDIR = DIR + "custom-keybindings/"
PREFIX = "soundboard-"


def _dconf(*args, stdin=None):
    try:
        return subprocess.run(["dconf", *args], input=stdin, capture_output=True,
                              text=True, check=False).stdout
    except OSError:
        return ""


class Keybindings:
    def __init__(self, app):
        self.app = app
        self._suspended = 0
        self._last = None
        source = Gio.SettingsSchemaSource.get_default()
        self.available = bool(source and source.lookup(MEDIA_KEYS, True))

    def suspend(self):
        """Lets a shortcut dialog see keys that are already bound."""
        self._suspended += 1
        self._apply({})

    def resume(self):
        self._suspended = max(0, self._suspended - 1)
        self.sync()

    def sync(self):
        if self._suspended:
            return
        wanted = {}
        for clip in self.app.library.clips.values():
            if clip.shortcut:
                wanted[clip.id] = (f"Soundboard: {clip.name}", clip.shortcut, f"soundboard-ctl play {clip.id}")
        settings = self.app.settings
        for key, name, command in (
            ("stop_shortcut", "Stop All Sounds", "stop"),
            ("voice_next_shortcut", "Next Voice Mode", "voice-next"),
            ("voice_prev_shortcut", "Previous Voice Mode", "voice-prev"),
            ("noise_shortcut", "Toggle Noise Reduction", "noise"),
        ):
            if settings.get(key):
                wanted[command] = (f"Soundboard: {name}", settings.get(key), f"soundboard-ctl {command}")
        for mode in MODES:
            accel = settings.get("voice_shortcuts").get(mode.id)
            if accel and mode.available:
                wanted[f"voice-{mode.id}"] = (f"Soundboard: {mode.name} Voice", accel,
                                              f"soundboard-ctl voice {mode.id}")
        self._apply(wanted)

    def _apply(self, wanted):
        if not self.available or wanted == self._last:
            return

        for entry in _dconf("list", SUBDIR).split():
            if entry.startswith(PREFIX) and entry[len(PREFIX):].rstrip("/") not in wanted:
                _dconf("reset", "-f", SUBDIR + entry)

        current = _dconf("read", DIR + "custom-keybindings").strip()
        try:
            paths = list(GLib.Variant.parse(GLib.VariantType.new("as"), current)) if current else []
        except GLib.Error:
            paths = []
        wanted_paths = {f"{SUBDIR}{PREFIX}{key}/": key for key in wanted}
        new_paths = [p for p in paths if not p.startswith(SUBDIR + PREFIX) or p in wanted_paths]
        new_paths += [p for p in wanted_paths if p not in new_paths]

        text = []
        if new_paths != paths:
            text += ["[/]", "custom-keybindings=" + GLib.Variant("as", new_paths).print_(True), ""]
        for key, (name, binding, command) in wanted.items():
            text += [f"[custom-keybindings/{PREFIX}{key}]",
                     "name=" + GLib.Variant("s", name).print_(False),
                     "binding=" + GLib.Variant("s", binding).print_(False),
                     "command=" + GLib.Variant("s", command).print_(False), ""]
        if text:
            _dconf("load", DIR, stdin="\n".join(text))
        self._last = dict(wanted)
