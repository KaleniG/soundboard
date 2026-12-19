# Soundboard

A simple GTK4 + libadwaita soundboard for GNOME. It plays sounds into a PipeWire
virtual microphone, **Soundboard Microphone**, which carries your voice mixed
with the sounds. Pick it as the input device in Vesktop, Discord, OBS or any
other app.

Because the UI is built only from stock libadwaita widgets and its CSS variables,
it follows your accent colour, light/dark style and text scaling.

## Features

- A grid of sound buttons: click to play, click again to stop
- **Folders as groups**: every folder inside the sound folder is its own group
- **Drag and drop**: drop audio files on the window to copy them into the sound
  folder, or onto a group to copy them into that folder. Dropping a folder
  creates a new group. Files that are not audio are skipped
- Rename any sound and set its volume
- **Global shortcuts** that work everywhere, even in games and with the window
  closed (a shortcut restarts its sound). They are GNOME custom shortcuts, so
  they work on Wayland and are listed in Settings ▸ Keyboard ▸ Custom Shortcuts
- Stop All, with its own shortcut
- Hear the sounds yourself (toggle) with separate volumes for you and for the mic
- Play sounds together or one at a time
- Runs in the background; optional start at login
- Plays almost anything thanks to GStreamer: MP3, OGG, Opus, FLAC, WAV, M4A/AAC, WMA…

Sounds live in `~/Music/Soundboard` by default (changeable in Preferences).
Names, shortcuts and volumes are stored in `.soundboard.json` inside that
folder, so they travel with it.

## How the audio is wired

    your mic ──► Easy Effects (if running) ──┐
                                             ├──► "Soundboard" sink ──► Soundboard Microphone
    Soundboard app (sounds) ─────────────────┘

The NixOS module sets this up in PipeWire. Your voice comes from Easy Effects'
processed microphone while it runs, and from the default input otherwise. All
links are passive: nothing runs, not even the real mic, until an app records
from the Soundboard Microphone. Easy Effects leaves the soundboard's streams
alone, even with "process all inputs/outputs" on.

### Voice chat settings

In Vesktop/Discord (Settings ▸ Voice & Video):

- Input Device: **Soundboard Microphone**
- Noise Suppression: **None**, and turn **Echo Cancellation off**. Otherwise
  they filter the sounds out. Use Easy Effects for noise reduction instead.

Don't set the Soundboard Microphone as the system default input: the voice
loopback falls back to the default input, so it would feed into itself.

## Use on NixOS

```nix
# flake.nix
inputs.soundboard = {
  url = "github:KaleniG/soundboard";
  inputs.nixpkgs.follows = "nixpkgs";
};

# a NixOS module
{ inputs, ... }: {
  imports = [ inputs.soundboard.nixosModules.default ];
  programs.soundboard.enable = true;
  # programs.soundboard.voiceSource = "easyeffects_source";  # the default
}
```

After switching, restart PipeWire (`systemctl --user restart pipewire wireplumber`)
or log out and back in so the Soundboard Microphone appears.

The module expects PipeWire with its PulseAudio server (`services.pipewire.pulse.enable`).
Global shortcuts need GNOME.

## Run / develop

    nix run                      # build and run (the virtual mic needs the NixOS module)
    nix develop                  # shell with GTK, libadwaita, PyGObject, GStreamer
    python -m soundboard.main

`soundboard-ctl play <sound-id>` and `soundboard-ctl stop` control a running
instance (this is what the shortcuts call). The app is D-Bus activatable, so
they also start it in the background when it isn't running.

## License

MIT
