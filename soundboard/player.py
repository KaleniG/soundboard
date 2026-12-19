"""Plays sounds with GStreamer: one pipeline per sound, so they can overlap.

Each sound goes to the "soundboard" PipeWire sink (which feeds the
Soundboard Microphone) and, when "Hear Sounds Yourself" is on, also to the
default output so you hear what you play.
"""

import gi

gi.require_version("Gst", "1.0")

from gi.repository import GLib, GObject, Gst  # noqa: E402

from . import APP_ID, MIC_SINK  # noqa: E402

Gst.init(None)

PLAYBIN_AUDIO = 0x2
PLAYBIN_SOFT_VOLUME = 0x10
STREAM_PROPS = f"props,application.id={APP_ID},application.icon_name={APP_ID}"


class Player(GObject.Object):
    __gsignals__ = {
        "started": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
        "stopped": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
        "error": (GObject.SignalFlags.RUN_FIRST, None, (str, str)),
    }

    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self._active = {}
        settings.connect("changed", self._on_setting)

    def is_playing(self, clip_id):
        return clip_id in self._active

    @property
    def playing(self):
        return bool(self._active)

    def play(self, clip):
        """Starts a sound; a sound that is already playing starts over."""
        self.stop(clip.id)
        if not self.settings.get("overlap"):
            self.stop_all()

        desc = (f"tee name=t t. ! queue ! audioconvert ! volume name=mic ! audioconvert ! audioresample "
                f"! pulsesink name=micsink device={MIC_SINK} client-name=Soundboard")
        if self.settings.get("hear_sounds"):
            desc += (" t. ! queue ! audioconvert ! volume name=mon ! audioconvert ! audioresample "
                     "! pulsesink name=monsink client-name=Soundboard")
        try:
            sinks = Gst.parse_bin_from_description(desc, True)
        except GLib.Error as e:
            self.emit("error", clip.id, e.message)
            return

        props = Gst.Structure.new_from_string(STREAM_PROPS)
        for name in ("micsink", "monsink"):
            sink = sinks.get_by_name(name)
            if sink:
                sink.set_property("stream-properties", props)
        mic, mon = sinks.get_by_name("mic"), sinks.get_by_name("mon")
        mic.set_property("volume", self.settings.get("mic_volume"))
        if mon:
            mon.set_property("volume", self.settings.get("monitor_volume"))

        pipeline = Gst.ElementFactory.make("playbin", None)
        pipeline.set_property("uri", Gst.filename_to_uri(clip.path))
        pipeline.set_property("flags", PLAYBIN_AUDIO | PLAYBIN_SOFT_VOLUME)
        pipeline.set_property("volume", max(0.0, clip.volume))
        pipeline.set_property("audio-sink", sinks)

        bus = pipeline.get_bus()
        bus.add_signal_watch()
        bus.connect("message", self._on_message, clip.id)
        self._active[clip.id] = {"pipeline": pipeline, "bus": bus, "mic": mic, "mon": mon}

        if pipeline.set_state(Gst.State.PLAYING) == Gst.StateChangeReturn.FAILURE:
            self._finish(clip.id)
            self.emit("error", clip.id, "The sound could not be played.")
            return
        self.emit("started", clip.id)

    def _on_message(self, bus, message, clip_id):
        entry = self._active.get(clip_id)
        if not entry or entry["bus"] is not bus:
            return
        if message.type == Gst.MessageType.EOS:
            self._finish(clip_id)
        elif message.type == Gst.MessageType.ERROR:
            err, _debug = message.parse_error()
            self._finish(clip_id)
            self.emit("error", clip_id, err.message)

    def _finish(self, clip_id):
        entry = self._active.pop(clip_id, None)
        if not entry:
            return
        entry["bus"].remove_signal_watch()
        entry["pipeline"].set_state(Gst.State.NULL)
        self.emit("stopped", clip_id)

    def stop(self, clip_id):
        self._finish(clip_id)

    def stop_all(self):
        for clip_id in list(self._active):
            self._finish(clip_id)

    def progress(self, clip_id):
        entry = self._active.get(clip_id)
        if not entry:
            return 0.0
        ok_pos, pos = entry["pipeline"].query_position(Gst.Format.TIME)
        ok_dur, dur = entry["pipeline"].query_duration(Gst.Format.TIME)
        if ok_pos and ok_dur and dur > 0:
            return min(1.0, pos / dur)
        return 0.0

    def _on_setting(self, _settings, key):
        if key == "mic_volume":
            for entry in self._active.values():
                entry["mic"].set_property("volume", self.settings.get(key))
        elif key == "monitor_volume":
            for entry in self._active.values():
                if entry["mon"]:
                    entry["mon"].set_property("volume", self.settings.get(key))
