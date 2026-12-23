{
  lib,
  python3Packages,
  wrapGAppsHook4,
  gobject-introspection,
  gtk4,
  libadwaita,
  glib,
  dconf,
  gst_all_1,
  gnome-settings-daemon,
  pulseaudio,
  rnnoise-plugin,
  ladspaPlugins,
  x42-plugins,
}:

let
  extensionUuid = "soundboard-osd@kalenig.github.io";
in

python3Packages.buildPythonApplication {
  pname = "soundboard";
  version = "0.2.0";
  pyproject = true;

  # only what the app is made of, so editing the README doesn't rebuild it
  src = lib.fileset.toSource {
    root = ./.;
    fileset = lib.fileset.unions [ ./pyproject.toml ./soundboard ./data ./extension ];
  };

  build-system = [ python3Packages.setuptools ];
  dependencies = [ python3Packages.pygobject3 ];

  nativeBuildInputs = [ wrapGAppsHook4 gobject-introspection ];
  buildInputs = [
    gtk4
    libadwaita
    gnome-settings-daemon # schema for the GNOME custom shortcuts
  ] ++ (with gst_all_1; [
    gstreamer
    gst-plugins-base
    gst-plugins-good # pulsesink, mpg123, flac, wavparse
    gst-plugins-bad
    gst-plugins-ugly
    gst-libav # aac/m4a, wma, ...
  ]);

  # one wrapper: python's, with the GApps environment, dconf (for the shortcuts),
  # pactl (to see when the Soundboard Microphone is in use) and the voice effect plugins:
  # RNNoise and swh (LADSPA), x42 Autotune (LV2), used through GStreamer.
  dontWrapGApps = true;
  preFixup = ''
    makeWrapperArgs+=("''${gappsWrapperArgs[@]}"
      --prefix PATH : ${lib.makeBinPath [ dconf pulseaudio ]}
      --prefix LADSPA_PATH : ${lib.makeSearchPath "lib/ladspa" [ rnnoise-plugin ladspaPlugins ]}
      --prefix LV2_PATH : ${lib.makeSearchPath "lib/lv2" [ x42-plugins ]})
  '';

  postInstall = ''
    install -Dm644 data/io.github.kalenig.Soundboard.desktop -t $out/share/applications
    install -Dm644 data/icons/io.github.kalenig.Soundboard.svg -t $out/share/icons/hicolor/scalable/apps
    install -Dm644 data/icons/io.github.kalenig.Soundboard{,-live}-symbolic.svg -t $out/share/icons/hicolor/symbolic/apps
    install -Dm644 data/io.github.kalenig.Soundboard.service -t $out/share/dbus-1/services
    substituteInPlace $out/share/dbus-1/services/io.github.kalenig.Soundboard.service --replace-fail @out@ $out
    install -Dm644 extension/metadata.json extension/extension.js -t $out/share/gnome-shell/extensions/${extensionUuid}
    install -Dm755 data/soundboard-ctl -t $out/bin
    substituteInPlace $out/bin/soundboard-ctl --replace-fail @gapplication@ ${lib.getBin glib}/bin/gapplication
  '';

  passthru = { inherit extensionUuid; };

  meta = {
    description = "GNOME soundboard and voice changer for a PipeWire virtual microphone";
    mainProgram = "soundboard";
    license = lib.licenses.mit;
    platforms = lib.platforms.linux;
  };
}
