{
  description = "Soundboard: a GNOME soundboard and voice changer that plays into a PipeWire virtual microphone";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-26.11";

  outputs = { self, nixpkgs }:
    let
      systems = [ "x86_64-linux" "aarch64-linux" ];
      forAll = f: nixpkgs.lib.genAttrs systems (system: f nixpkgs.legacyPackages.${system});
    in
    {
      packages = forAll (pkgs: rec {
        soundboard = pkgs.callPackage ./package.nix { };
        default = soundboard;
      });

      overlays.default = final: _prev: {
        soundboard = final.callPackage ./package.nix { };
      };

      # programs.soundboard.enable = true;  → the app + the Soundboard Microphone
      nixosModules.default = import ./nix/module.nix;

      # home-manager: the voice mode popup extension (on by default once imported)
      homeManagerModules.default = import ./nix/hm-module.nix;

      # syntax errors, undefined names, unused imports
      checks = forAll (pkgs: {
        pyflakes = pkgs.runCommand "soundboard-pyflakes" { nativeBuildInputs = [ pkgs.python3Packages.pyflakes ]; } ''
          pyflakes ${./soundboard}
          touch $out
        '';
      });

      devShells = forAll (pkgs: {
        default = pkgs.mkShell {
          inputsFrom = [ self.packages.${pkgs.stdenv.hostPlatform.system}.default ];
        };
      });
    };
}
