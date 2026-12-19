__version__ = "0.1.0"

APP_ID = "io.github.kalenig.Soundboard"

# node.name of the PipeWire sink from modules/soundboard.nix. Everything played
# into it ends up in the "Soundboard Microphone" source, mixed with your voice.
MIC_SINK = "soundboard"
