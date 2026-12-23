__version__ = "0.2.0"

APP_ID = "io.github.kalenig.Soundboard"

# node.name of the PipeWire sink from nix/module.nix. Everything played into it
# (the sounds and your processed voice) ends up in the "Soundboard Microphone".
MIC_SINK = "soundboard"
# node.name of the "Soundboard Microphone" source itself.
MIC_SOURCE = "soundboard_mic"
