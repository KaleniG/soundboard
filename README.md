# Soundboard

A GTK4 + libadwaita soundboard and voice changer for GNOME. It puts your
microphone, with an optional voice effect, and the sounds you play into a PipeWire
virtual microphone, **Soundboard Microphone**. Pick it as the input device in
Vesktop, Discord, OBS or any other app.

Because the UI is built only from stock libadwaita widgets and its CSS variables,
it follows your accent colour, light/dark style and text scaling.

## Features

### Voice

- **Voice modes**, one at a time: Normal, Reverb, Low Voice, Autotune, Chipmunk,
  Robot, Demon, Radio, Echo Cave, Alien, 8-Bit and Underwater
- **Noise Reduction** (RNNoise) on top of any mode, with adjustable strength
- A **global shortcut** for each mode, plus Next / Previous Voice Mode
  (e.g. Super+Alt+Right / Left) and Toggle Noise Reduction
- A **popup** that fades out when the mode changes: GNOME's own on-screen display
  (the volume-key popup) through the bundled *Soundboard OSD* Shell extension,
  or a short notification without it
- **Test** button to hear your voice with the effect (use headphones)
- Choose the microphone, and the voice volume, in Preferences
- The microphone is only opened while an app records the Soundboard Microphone
  (e.g. you are in a call), so the mic indicator stays off otherwise

### Sounds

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
- A **top bar icon** while Soundboard runs, which changes while a sound plays or
  your voice is live. Its menu stops the sounds, opens the window or quits.
  Preferences can limit it to only while in use. GNOME needs the
  [AppIndicator extension](https://extensions.gnome.org/extension/615/appindicator-support/)
- Plays almost anything thanks to GStreamer: MP3, OGG, Opus, FLAC, WAV, M4A/AAC, WMA…

Sounds live in `~/Music/Soundboard` by default (changeable in Preferences).
Names, shortcuts and volumes are stored in `.soundboard.json` inside that
folder, so they travel with it.

## How the audio is wired

    your mic ──► Soundboard (noise reduction ─► voice mode) ──┐
                                                              ├──► "Soundboard" sink ──► Soundboard Microphone
                 Soundboard (sounds) ─────────────────────────┘

The NixOS module creates the sink and the Soundboard Microphone in PipeWire; the
app does the rest with GStreamer (RNNoise and swh LADSPA plugins, x42 Autotune
LV2). It watches PipeWire with `pactl subscribe` and opens your microphone only
while something records from the Soundboard Microphone.

Your voice only reaches the Soundboard Microphone while Soundboard runs, so
**Start at Login** is on by default (it starts hidden, in the background).

### Voice chat settings

In Vesktop/Discord (Settings ▸ Voice & Video):

- Input Device: **Soundboard Microphone**
- Noise Suppression: **None**, and turn **Echo Cancellation** and **Automatic
  Gain Control off**. Otherwise they filter out the sounds and the effects.
  Use Soundboard’s Noise Reduction instead.

Soundboard never records the Soundboard Microphone itself, so it is safe even as
the system default input, but you would hear your effects in every app.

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
}

# home-manager (for the voice mode popup): importing it turns the extension on
home-manager.sharedModules = [ inputs.soundboard.homeManagerModules.default ];
# programs.soundboard.osd = false;  # to leave it off
```

After switching, restart PipeWire (`systemctl --user restart pipewire wireplumber`)
or log out and back in so the Soundboard Microphone appears.

The module expects PipeWire with its PulseAudio server (`services.pipewire.pulse.enable`).
Global shortcuts need GNOME.

## Run / develop

    nix run                      # build and run (the virtual mic needs the NixOS module)
    nix develop                  # shell with GTK, libadwaita, PyGObject, GStreamer
    python -m soundboard.main

`soundboard-ctl play <sound-id>`, `stop`, `voice <mode>`, `voice-next`,
`voice-prev` and `noise` control a running instance (this is what the shortcuts
call). The app is D-Bus activatable, so
they also start it in the background when it isn't running.

## License

MIT
