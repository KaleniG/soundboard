# NixOS module: installs Soundboard and the PipeWire plumbing it plays into.
#
#   your mic ──► Soundboard app (noise reduction + voice mode) ──┐
#                                                                ├──► "soundboard" sink ──► Soundboard Microphone
#                Soundboard app (sounds) ────────────────────────┘
#
# The app opens the real mic only while something records from the
# Soundboard Microphone, and the loopback below is passive, so nothing runs
# until an app (Vesktop in a call, say) actually uses it.
{ config, lib, pkgs, ... }:

let
  cfg = config.programs.soundboard;
in
{
  imports = [
    (lib.mkRemovedOptionModule [ "programs" "soundboard" "voiceSource" ]
      "Soundboard now records your microphone itself (with its own voice effects); pick the microphone in its Preferences.")
  ];

  options.programs.soundboard = {
    enable = lib.mkEnableOption "Soundboard (soundboard + voice changer) and its “Soundboard Microphone” PipeWire virtual microphone";

    package = lib.mkOption {
      type = lib.types.package;
      default = pkgs.callPackage ../package.nix { };
      defaultText = lib.literalExpression "pkgs.callPackage ./package.nix { }";
      description = "The Soundboard package to install.";
    };
  };

  config = lib.mkIf cfg.enable {
    environment.systemPackages = [ cfg.package ];

    services.pipewire.extraConfig.pipewire."90-soundboard" = {
      "context.objects" = [
        {
          # The mixing point: the app plays your processed voice and the sounds here.
          factory = "adapter";
          args = {
            "factory.name" = "support.null-audio-sink";
            "node.name" = "soundboard";
            "node.description" = "Soundboard";
            "media.class" = "Audio/Sink";
            "audio.position" = [ "FL" "FR" ];
            # never picked as the default output
            "priority.session" = 0;
            "priority.driver" = 0;
            "monitor.channel-volumes" = true;
          };
        }
      ];

      "context.modules" = [
        {
          # The mix as a microphone other apps can record from.
          name = "libpipewire-module-loopback";
          args = {
            "node.description" = "Soundboard Microphone";
            "capture.props" = {
              "node.name" = "soundboard_mix_in";
              "stream.capture.sink" = true;
              "target.object" = "soundboard";
              "node.dont-reconnect" = true;
              "node.passive" = true;
            };
            "playback.props" = {
              "node.name" = "soundboard_mic";
              "node.description" = "Soundboard Microphone";
              "media.class" = "Audio/Source";
              "audio.position" = [ "FL" "FR" ];
              # never picked as the default input (that would loop it into itself)
              "priority.session" = 0;
            };
          };
        }
      ];
    };
  };
}
