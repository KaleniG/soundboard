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
}:

python3Packages.buildPythonApplication {
  pname = "soundboard";
  version = "0.1.0";
  pyproject = true;

  src = lib.cleanSource ./.;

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

  # one wrapper: python's, with the GApps environment and dconf (for the shortcuts)
  dontWrapGApps = true;
  preFixup = ''
    makeWrapperArgs+=("''${gappsWrapperArgs[@]}" --prefix PATH : ${lib.makeBinPath [ dconf ]})
  '';

  postInstall = ''
    install -Dm644 data/io.github.kalenig.Soundboard.desktop -t $out/share/applications
    install -Dm644 data/icons/io.github.kalenig.Soundboard.svg -t $out/share/icons/hicolor/scalable/apps
    install -Dm644 data/icons/io.github.kalenig.Soundboard-symbolic.svg -t $out/share/icons/hicolor/symbolic/apps
    install -Dm644 data/io.github.kalenig.Soundboard.service -t $out/share/dbus-1/services
    substituteInPlace $out/share/dbus-1/services/io.github.kalenig.Soundboard.service --replace-fail @out@ $out
    install -Dm755 data/soundboard-ctl -t $out/bin
    substituteInPlace $out/bin/soundboard-ctl --replace-fail @gapplication@ ${lib.getBin glib}/bin/gapplication
  '';

  meta = {
    description = "Simple GNOME soundboard that plays sounds into a PipeWire virtual microphone";
    mainProgram = "soundboard";
    license = lib.licenses.mit;
    platforms = lib.platforms.linux;
  };
}
