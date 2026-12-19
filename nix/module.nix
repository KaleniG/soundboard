# NixOS module: installs Soundboard and the PipeWire plumbing it plays into.
#
#   your mic ──► Easy Effects (if running) ──┐
#                                            ├──► "soundboard" sink ──► Soundboard Microphone
#   Soundboard app (sounds) ─────────────────┘
#
# All the loopbacks are passive, so nothing (not even the real mic) runs
# until an app actually records from the Soundboard Microphone.
{ config, lib, pkgs, ... }:

let
  cfg = config.programs.soundboard;
in
{
  options.programs.soundboard = {
    enable = lib.mkEnableOption "Soundboard and its “Soundboard Microphone” PipeWire virtual microphone";

    package = lib.mkOption {
      type = lib.types.package;
      default = pkgs.callPackage ../package.nix { };
      defaultText = lib.literalExpression "pkgs.callPackage ./package.nix { }";
      description = "The Soundboard package to install.";
    };

    voiceSource = lib.mkOption {
      type = lib.types.str;
      default = "easyeffects_source";
      description = ''
        PipeWire node mixed into the Soundboard Microphone as your voice. When it
        does not exist (e.g. Easy Effects is not running) the default input is used.
      '';
    };
  };

  config = lib.mkIf cfg.enable {
    environment.systemPackages = [ cfg.package ];

    services.pipewire.extraConfig.pipewire."90-soundboard" = {
      "context.objects" = [
        {
          # The mixing point: the app plays sounds here, the voice loopback feeds in.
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
          # Your voice into the mix.
          name = "libpipewire-module-loopback";
          args = {
            "node.description" = "Soundboard Voice";
            "capture.props" = {
              "node.name" = "soundboard_voice_in";
              "target.object" = cfg.voiceSource;
              "node.passive" = true;
            };
            "playback.props" = {
              "node.name" = "soundboard_voice_out";
              "target.object" = "soundboard";
              "node.dont-reconnect" = true;
              "node.passive" = true;
            };
          };
        }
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
