# Home Manager module: turns on the "Soundboard OSD" GNOME Shell extension,
# which shows voice mode changes in GNOME's own popup (like the volume keys).
# The app and the Soundboard Microphone come from the NixOS module.
{ config, lib, pkgs, ... }:

let
  cfg = config.programs.soundboard;
in
{
  options.programs.soundboard = {
    osd = lib.mkEnableOption "the Soundboard OSD GNOME Shell extension (the voice mode popup)" // {
      default = true;
    };

    package = lib.mkOption {
      type = lib.types.package;
      default = pkgs.callPackage ../package.nix { };
      defaultText = lib.literalExpression "pkgs.callPackage ./package.nix { }";
      description = "The Soundboard package that provides the extension.";
    };
  };

  config = lib.mkIf cfg.osd {
    # GNOME finds extensions in the user profile, not in the system one.
    home.packages = [ cfg.package ];
    # Lists from several modules are concatenated, so this adds to the others.
    dconf.settings."org/gnome/shell".enabled-extensions = [ cfg.package.extensionUuid ];
  };
}
