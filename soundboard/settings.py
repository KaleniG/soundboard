"""App-wide settings, kept as JSON in ~/.config/soundboard/settings.json."""

import json
import os

from gi.repository import GLib, GObject

from . import APP_ID

CONFIG_DIR = os.path.join(GLib.get_user_config_dir(), "soundboard")
PATH = os.path.join(CONFIG_DIR, "settings.json")
AUTOSTART = os.path.join(GLib.get_user_config_dir(), "autostart", APP_ID + ".desktop")

DEFAULTS = {
    "library": "",            # empty: ~/Music/Soundboard
    "hear_sounds": True,      # also play on your own speakers/headphones
    "monitor_volume": 0.8,
    "mic_volume": 1.0,
    "overlap": True,          # several sounds at once
    "background": True,       # keep running (and shortcuts working) when closed
    "autostart": True,        # your voice only reaches the Soundboard Microphone while we run
    "tray": "always",         # top bar icon: "always" (while we run) or "active" (only while in use)
    "stop_shortcut": "",
    "tab": "sounds",          # last open tab: "sounds" or "voice"
    # ---- voice ----
    "voice_enabled": True,    # send your microphone into the Soundboard Microphone
    "voice_input": "",        # PipeWire source name; empty: the default input
    "voice_volume": 1.0,
    "voice_mode": "normal",   # one voice mode at a time, see voice.MODES
    "noise_reduction": False,  # RNNoise, on top of any mode
    "noise_threshold": 50,    # RNNoise voice detection threshold (%): below it is silence
    "voice_osd": True,        # popup when the mode changes
    "voice_shortcuts": {},    # mode id -> accelerator
    "voice_next_shortcut": "",
    "voice_prev_shortcut": "",
    "noise_shortcut": "",
}


def default_library():
    music = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_MUSIC)
    return os.path.join(music or os.path.join(GLib.get_home_dir(), "Music"), "Soundboard")


class Settings(GObject.Object):
    __gsignals__ = {"changed": (GObject.SignalFlags.RUN_FIRST, None, (str,))}

    def __init__(self):
        super().__init__()
        self._data = dict(DEFAULTS)
        try:
            with open(PATH, encoding="utf-8") as f:
                stored = json.load(f)
            if isinstance(stored, dict):
                self._data.update({k: v for k, v in stored.items() if k in DEFAULTS})
        except (OSError, ValueError):
            pass

    def get(self, key):
        value = self._data[key]
        return dict(value) if isinstance(value, dict) else value

    def set(self, key, value):
        if self._data.get(key) == value:
            return
        self._data[key] = dict(value) if isinstance(value, dict) else value
        os.makedirs(CONFIG_DIR, exist_ok=True)
        tmp = PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self._data, f, indent=2)
        os.replace(tmp, PATH)
        self.emit("changed", key)

    @property
    def library_path(self):
        return os.path.expanduser(self._data["library"] or default_library())


def apply_autostart(enabled):
    if not enabled:
        try:
            os.remove(AUTOSTART)
        except FileNotFoundError:
            pass
        return
    os.makedirs(os.path.dirname(AUTOSTART), exist_ok=True)
    with open(AUTOSTART, "w", encoding="utf-8") as f:
        f.write(
            "[Desktop Entry]\n"
            "Type=Application\n"
            "Name=Soundboard\n"
            "Comment=Keep soundboard shortcuts ready\n"
            "Exec=soundboard --gapplication-service\n"
            f"Icon={APP_ID}\n"
            "NoDisplay=true\n"
            "X-GNOME-Autostart-enabled=true\n"
        )
