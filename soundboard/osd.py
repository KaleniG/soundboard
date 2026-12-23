"""A small popup that fades out, shown when the voice mode changes.

Uses GNOME's own on-screen display (the popup the volume keys show) through
the bundled "Soundboard OSD" Shell extension. Without the extension it falls
back to a short notification that doesn't stay in the message list.
"""

from gi.repository import Gio, GLib

ICON = "audio-input-microphone-symbolic"


class Osd:
    def __init__(self):
        self._bus = None
        self._notification_id = 0

    def _connection(self):
        if self._bus is None:
            try:
                self._bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            except GLib.Error:
                return None
        return self._bus

    def show(self, label, icon=ICON):
        bus = self._connection()
        if not bus:
            return
        bus.call("org.gnome.Shell", "/io/github/kalenig/Soundboard/Osd", "io.github.kalenig.Soundboard.Osd",
                 "Show", GLib.Variant("(ssd)", (icon, label, -1.0)), None,
                 Gio.DBusCallFlags.NO_AUTO_START, 1000, None, self._shown, (label, icon))

    def _shown(self, bus, result, data):
        try:
            bus.call_finish(result)
        except GLib.Error:
            self._notify(*data)  # the extension isn't enabled

    def _notify(self, label, icon):
        hints = {"transient": GLib.Variant("b", True), "urgency": GLib.Variant("y", 0),
                 "x-gnome-stack": GLib.Variant("s", "soundboard-voice")}
        params = GLib.Variant("(susssasa{sv}i)", ("Soundboard", self._notification_id, icon, label, "",
                                                  [], hints, 1500))

        def done(b, result):
            try:
                self._notification_id = b.call_finish(result).unpack()[0]
            except GLib.Error:
                pass

        self._bus.call("org.freedesktop.Notifications", "/org/freedesktop/Notifications",
                       "org.freedesktop.Notifications", "Notify", params, GLib.VariantType("(u)"),
                       Gio.DBusCallFlags.NONE, 1000, None, done)
