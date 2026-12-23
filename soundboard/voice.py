"""Your microphone, with effects, into the Soundboard Microphone.

    real mic ─► [noise reduction] ─► [one voice mode] ─► "soundboard" sink ─► Soundboard Microphone
                                                     └─► your headphones (only while testing)

The mic is opened only while something records from the Soundboard Microphone
(Vesktop in a call, a mic test, ...) or while you test your voice, so the
microphone indicator is off the rest of the time. That is found out by
watching PulseAudio (PipeWire) events with `pactl subscribe`.

Changing the mode rebuilds the pipeline, which takes a few milliseconds.
"""

import json
import time
from dataclasses import dataclass, field

import gi

gi.require_version("Gst", "1.0")

from gi.repository import Gio, GLib, GObject, Gst  # noqa: E402

from . import APP_ID, MIC_SINK, MIC_SOURCE  # noqa: E402

Gst.init(None)

def _stream_props(media_name):
    props = Gst.Structure.new_empty("props")
    for key, value in (("application.id", APP_ID), ("application.icon_name", APP_ID),
                       ("application.name", "Soundboard"), ("media.name", media_name)):
        props.set_value(key, value)
    return props


RNNOISE = "ladspa-librnnoise-ladspa-so-noise-suppressor-mono"
RINGMOD = "ladspa-ringmod-1188-so-ringmod-1i1o1l"
FLANGER = "ladspa-flanger-1191-so-flanger"
CHORUS = "ladspa-multivoice-chorus-1201-so-multivoicechorus"
DECIMATOR = "ladspa-decimator-1202-so-decimator"
AUTOTUNE = "gareus-org-oss-lv2-fat1"
MS = 1_000_000  # audioecho takes nanoseconds

RETRY_FIRST, RETRY_MAX = 3, 60  # seconds between tries when the microphone doesn't open
STABLE = 10  # seconds it has to work before a problem counts as a new one


@dataclass(frozen=True)
class Mode:
    id: str
    name: str
    description: str
    chain: str  # GStreamer elements between the mic and the output (mono F32 at 48 kHz)
    needs: tuple = field(default=())

    @property
    def available(self):
        return all(Gst.ElementFactory.find(e) for e in self.needs)


MODES = [
    Mode("normal", "Normal", "Your own voice", "identity"),
    Mode("reverb", "Reverb", "Like singing in a big hall",
         "freeverb room-size=0.82 damping=0.35 level=0.38 width=0.6 ! volume volume=1.3", ("freeverb",)),
    Mode("deep", "Low Voice", "A deeper voice",
         "pitch pitch=0.78", ("pitch",)),
    Mode("autotune", "Autotune", "Snaps your voice to the notes, for singing",
         f"{AUTOTUNE} corr=1 fastmode=true filter=0.02 bias=0 "
         + " ".join(f"m{n:02d}=true" for n in range(12)), (AUTOTUNE,)),
    Mode("chipmunk", "Chipmunk", "Tiny and squeaky",
         "pitch pitch=1.7", ("pitch",)),
    Mode("robot", "Robot", "Beep boop",
         f"{RINGMOD} frequency=60 modulation-depth=1.7 sine-level=1 "
         f"! audioecho max-delay={20 * MS} delay={9 * MS} intensity=0.5 feedback=0.55 ! volume volume=1.6", (RINGMOD,)),
    Mode("demon", "Demon", "Deep, rough and echoing",
         "pitch pitch=0.62 ! audioamplify amplification=3 clipping-method=clip "
         "! volume volume=0.5 ! freeverb room-size=0.55 damping=0.5 level=0.28", ("pitch", "freeverb")),
    Mode("radio", "Radio", "Walkie-talkie over a bad line",
         "audiochebband mode=band-pass lower-frequency=380 upper-frequency=3000 poles=4 "
         "! audioamplify amplification=4 clipping-method=clip ! volume volume=0.45"),
    Mode("cave", "Echo Cave", "Hello… hello… hello…",
         f"audioecho max-delay={400 * MS} delay={260 * MS} intensity=0.45 feedback=0.42 "
         "! freeverb room-size=0.9 damping=0.2 level=0.25", ("freeverb",)),
    Mode("alien", "Alien", "Greetings, earthlings",
         f"pitch pitch=1.22 ! {RINGMOD} frequency=420 modulation-depth=0.8 sine-level=1 "
         f"! {FLANGER} delay-base=4 max-slowdown=3 lfo-frequency=2 feedback=0.6 ! volume volume=1.5", ("pitch", RINGMOD, FLANGER)),
    Mode("arcade", "8-Bit", "Crunchy retro console",
         f"{DECIMATOR} bit-depth=5 sample-rate=8000 ! volume volume=1.2", (DECIMATOR,)),
    Mode("underwater", "Underwater", "Blub blub",
         f"audiocheblimit mode=low-pass cutoff=520 poles=4 "
         f"! {CHORUS} number-of-voices=3 delay-base=12 voice-separation=1.5 detune=5 lfo-frequency=3 "
         f"output-attenuation=-3 ! freeverb room-size=0.6 damping=0.8 level=0.45 ! volume volume=1.0",
         ("freeverb", CHORUS)),
]
MODES_BY_ID = {m.id: m for m in MODES}


def available_modes():
    return [m for m in MODES if m.available]


def _run_pactl(args, callback):
    """Runs pactl asynchronously; callback(stdout or None)."""
    try:
        proc = Gio.Subprocess.new(["pactl", *args], Gio.SubprocessFlags.STDOUT_PIPE
                                  | Gio.SubprocessFlags.STDERR_SILENCE)
    except GLib.Error:
        callback(None)
        return

    def done(p, result):
        try:
            ok, out, _err = p.communicate_utf8_finish(result)
        except GLib.Error:
            ok, out = False, None
        callback(out if ok and p.get_successful() else None)

    proc.communicate_utf8_async(None, None, done)


class AudioGraph(GObject.Object):
    """Watches PipeWire through pactl: microphones and who records the Soundboard Microphone."""

    __gsignals__ = {"changed": (GObject.SignalFlags.RUN_FIRST, None, ())}

    def __init__(self):
        super().__init__()
        self.inputs = []          # [(name, description)] real microphones
        self.default_input = ""
        self.listeners = 0        # streams recording from the Soundboard Microphone
        self.mic_present = False  # the NixOS module's Soundboard Microphone exists
        self.ok = False           # pactl worked at least once
        self._proc = None
        self._refresh_source = 0
        self._busy = False
        self._again = False
        self._subscribe()
        self.refresh()

    # ---- events -------------------------------------------------------------
    def _subscribe(self):
        try:
            self._proc = Gio.Subprocess.new(["pactl", "subscribe"], Gio.SubprocessFlags.STDOUT_PIPE
                                            | Gio.SubprocessFlags.STDERR_SILENCE)
        except GLib.Error:
            GLib.timeout_add_seconds(5, self._resubscribe)
            return
        stream = Gio.DataInputStream.new(self._proc.get_stdout_pipe())
        stream.read_line_async(GLib.PRIORITY_DEFAULT, None, self._on_line, stream)

    def _resubscribe(self):
        self._subscribe()
        self.refresh()
        return GLib.SOURCE_REMOVE

    def _on_line(self, stream, result, _data):
        try:
            line, _length = stream.read_line_finish_utf8(result)
        except GLib.Error:
            line = None
        if line is None:  # pactl exited (PipeWire restarted?): start over in a bit
            self._proc = None
            GLib.timeout_add_seconds(2, self._resubscribe)
            return
        if " on source" in line or " on server" in line or " on card" in line:
            self.refresh()
        stream.read_line_async(GLib.PRIORITY_DEFAULT, None, self._on_line, stream)

    def refresh(self):
        """Re-reads the graph soon; bursts of events are coalesced."""
        if not self._refresh_source:
            self._refresh_source = GLib.timeout_add(120, self._do_refresh)

    # ---- reading ------------------------------------------------------------
    def _do_refresh(self):
        self._refresh_source = 0
        if self._busy:
            self._again = True
            return GLib.SOURCE_REMOVE
        self._busy = True
        results = {}

        def got(key, out):
            results[key] = out
            if len(results) == 3:
                self._busy = False
                self._parse(results)
                if self._again:
                    self._again = False
                    self.refresh()

        _run_pactl(["-f", "json", "info"], lambda o: got("info", o))
        _run_pactl(["-f", "json", "list", "sources"], lambda o: got("sources", o))
        _run_pactl(["-f", "json", "list", "source-outputs"], lambda o: got("outputs", o))
        return GLib.SOURCE_REMOVE

    def _parse(self, results):
        try:
            info = json.loads(results["info"])
            sources = json.loads(results["sources"])
            outputs = json.loads(results["outputs"])
        except (TypeError, ValueError):
            self.ok = False
            self.emit("changed")
            return

        mic_index, inputs = None, []
        for s in sources:
            name = s.get("name", "")
            props = s.get("properties", {})
            if name == MIC_SOURCE:
                mic_index = s.get("index")
            elif props.get("media.class", "").startswith("Audio/Source") and not name.endswith(".monitor"):
                inputs.append((name, s.get("description") or name))

        state = (inputs, info.get("default_source_name", ""), mic_index is not None,
                 sum(1 for o in outputs if mic_index is not None and o.get("source") == mic_index))
        changed = not self.ok or state != (self.inputs, self.default_input, self.mic_present, self.listeners)
        self.inputs, self.default_input, self.mic_present, self.listeners = state
        self.ok = True
        if changed:
            self.emit("changed")

    def resolve_input(self, wanted):
        """The microphone to record: the chosen one, else the default, never our own mic."""
        names = [n for n, _ in self.inputs]
        if wanted and wanted in names:
            return wanted
        if self.default_input in names:
            return self.default_input
        return names[0] if names else None


class VoiceEngine(GObject.Object):
    """Runs the mic → effects → Soundboard Microphone pipeline when it is needed."""

    __gsignals__ = {
        "state-changed": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "error": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
    }

    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.graph = AudioGraph()
        self.testing = False      # hear your own voice through your headphones
        self.running = False
        self.noise_available = bool(Gst.ElementFactory.find(RNNOISE))
        self._pipeline = None
        self._bus = None
        self._built_for = None
        self._retry_source = 0
        self._failures = 0        # in a row
        self._last_error = None
        self._playing_since = None
        self.graph.connect("changed", lambda *_: self._update())
        settings.connect("changed", self._on_setting)

    # ---- modes -------------------------------------------------------------
    @property
    def mode(self):
        mode = MODES_BY_ID.get(self.settings.get("voice_mode"))
        return mode if mode and mode.available else MODES[0]

    def set_mode(self, mode_id):
        if mode_id in MODES_BY_ID and MODES_BY_ID[mode_id].available:
            self.settings.set("voice_mode", mode_id)

    def step_mode(self, delta):
        modes = available_modes()
        index = modes.index(self.mode) if self.mode in modes else 0
        self.set_mode(modes[(index + delta) % len(modes)].id)

    def set_testing(self, testing):
        if self.testing != testing:
            self.testing = testing
            self._forget_failures()
            self._update()

    # ---- pipeline ----------------------------------------------------------
    def _wanted(self):
        """What the pipeline should look like now, or None when it should not run."""
        if not self.settings.get("voice_enabled") or not self.graph.ok:
            return None
        if not self.testing and not (self.graph.mic_present and self.graph.listeners):
            return None
        device = self.graph.resolve_input(self.settings.get("voice_input"))
        if not device:
            return None
        noise = self.settings.get("noise_reduction") and self.noise_available
        return (device, self.mode.id, noise, self.testing, self.graph.mic_present)

    def _update(self):
        wanted = self._wanted()
        if wanted is None:
            self._forget_failures()
        if wanted == self._built_for and (wanted is None or self._pipeline):
            return
        self._stop()
        if wanted:
            self._start(wanted)
        self._set_running(self._pipeline is not None)

    def _start(self, wanted):
        device, mode_id, noise, testing, to_mic = wanted
        mode = MODES_BY_ID[mode_id]
        chain = ["pulsesrc name=src client-name=Soundboard buffer-time=40000 latency-time=10000",
                 "audio/x-raw,format=F32LE,rate=48000,channels=1",
                 "queue max-size-buffers=0 max-size-bytes=0 max-size-time=200000000 leaky=downstream"]
        if noise:
            chain += ["audioconvert", f"{RNNOISE} name=nr vad-threshold={int(self.settings.get('noise_threshold'))}"]
        chain += ["audioconvert", mode.chain, "audioconvert",
                  f"volume name=gain volume={self.settings.get('voice_volume')}",
                  "audioconvert", "audioresample", "tee name=t"]
        desc = " ! ".join(chain)
        if to_mic:
            desc += (f" t. ! queue ! audioconvert ! pulsesink name=micsink device={MIC_SINK} "
                     "client-name=Soundboard sync=false buffer-time=60000 latency-time=10000")
        if testing:
            desc += (" t. ! queue ! audioconvert ! pulsesink name=monsink client-name=Soundboard "
                     "sync=false buffer-time=60000 latency-time=10000")
        if not to_mic and not testing:
            return
        try:
            pipeline = Gst.parse_launch(desc)
        except GLib.Error as e:
            self._failed(e.message)
            return

        src = pipeline.get_by_name("src")
        src.set_property("device", device)
        src.set_property("stream-properties", _stream_props("Voice Effects input"))
        for name, title in (("micsink", "Voice Effects"), ("monsink", "Voice Effects test")):
            sink = pipeline.get_by_name(name)
            if sink:
                sink.set_property("stream-properties", _stream_props(title))

        bus = pipeline.get_bus()
        bus.add_signal_watch()
        bus.connect("message", self._on_message)
        self._pipeline, self._bus, self._built_for = pipeline, bus, wanted
        if pipeline.set_state(Gst.State.PLAYING) == Gst.StateChangeReturn.FAILURE:
            self._stop()
            self._failed("The microphone could not be opened.")

    def _stop(self):
        if self._pipeline:
            self._bus.remove_signal_watch()
            self._pipeline.set_state(Gst.State.NULL)
        self._pipeline = self._bus = None
        self._built_for = None
        self._playing_since = None

    def _on_message(self, bus, message):
        if bus is not self._bus:
            return
        if message.type == Gst.MessageType.ERROR:
            err, _debug = message.parse_error()
            if self._playing_since and time.monotonic() - self._playing_since > STABLE:
                self._forget_failures()  # it worked until now: a new problem
            self._stop()
            self._set_running(False)
            self._failed(err.message)
        elif message.type == Gst.MessageType.STATE_CHANGED and message.src is self._pipeline:
            if message.parse_state_changed()[1] == Gst.State.PLAYING:
                self._playing_since = time.monotonic()

    def _failed(self, text):
        """Tries again later, waiting longer each time; the same problem is reported only once."""
        self._failures += 1
        if text != self._last_error:
            self._last_error = text
            self.emit("error", text)
        if not self._retry_source:
            wait = min(RETRY_MAX, RETRY_FIRST * 2 ** min(self._failures - 1, 10))
            self._retry_source = GLib.timeout_add_seconds(wait, self._retry)

    def _retry(self):
        self._retry_source = 0
        self._update()
        return GLib.SOURCE_REMOVE

    def _forget_failures(self):
        self._failures = 0
        self._last_error = None
        if self._retry_source:
            GLib.source_remove(self._retry_source)
            self._retry_source = 0

    def _set_running(self, running):
        if running != self.running:
            self.running = running
        self.emit("state-changed")

    def shutdown(self):
        self._stop()

    def _on_setting(self, _settings, key):
        if key == "voice_volume":
            if self._pipeline:
                self._pipeline.get_by_name("gain").set_property("volume", self.settings.get(key))
        elif key == "noise_threshold":
            nr = self._pipeline.get_by_name("nr") if self._pipeline else None
            if nr:
                nr.set_property("vad-threshold", int(self.settings.get(key)))
        elif key in ("voice_enabled", "voice_mode", "noise_reduction", "voice_input"):
            self._forget_failures()
            self._update()
