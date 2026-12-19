{
  description = "OS-103 isolated Spark experiment";
  inputs.nixpkgs.url = "https://releases.nixos.org/nixos/26.05/nixos-26.05.12297.cd4ea8d57de1/nixexprs.tar.xz";

  outputs = { self, nixpkgs }:
    let
      system = "aarch64-linux";
      pkgs = nixpkgs.legacyPackages.${system};
      source = builtins.fromJSON (builtins.readFile ./source.json);
      desktop = ./upstream/modules/desktop-cosmic.nix;
      branding = ./upstream/modules/branding.nix;
      baseline = ./upstream/modules/software-baseline.nix;
      input = ./upstream/modules/input-method.nix;
      mkGuest = modules: nixpkgs.lib.nixosSystem {
        inherit system;
        modules = [ ./guest.nix ] ++ modules;
      };
      probe = mkGuest [];
      cosmic = mkGuest [ desktop ];
      branded = cosmic.extendModules { modules = [ branding ]; };
      catalog = branded.extendModules {
        modules = [ baseline { autonix.imageRole = "target"; } ];
      };
      full = catalog.extendModules { modules = [ input ]; };
      # Evaluate only the original x64 target from the pinned upstream outputs.
      upstream = (import ./upstream/flake.nix).outputs { inherit self nixpkgs; };
      bundle = profile: guest:
        let
          cfg = guest.config;
          top = cfg.system.build.toplevel;
          root = pkgs.callPackage "${nixpkgs}/nixos/lib/make-ext4-fs.nix" {
            storePaths = [ top ];
            volumeLabel = "os103";
            populateImageCommands = "mkdir -p ./files/etc";
          };
          manifest = pkgs.writeText "os103-manifest.json" (builtins.toJSON {
            inherit profile source;
            system = guest.pkgs.stdenv.hostPlatform.system;
            machine = "virt";
            disk = "raw";
            init = "${top}/init";
            root = cfg.fileSystems."/".device;
            console = "ttyAMA0";
            drivers = cfg.boot.initrd.availableKernelModules;
            cosmic = cfg.services.desktopManager.cosmic.enable;
            greeter = cfg.services.displayManager.cosmic-greeter.enable;
            graphics = cfg.hardware.graphics.enable;
            pipewire32 = cfg.services.pipewire.alsa.support32Bit;
          });
        in pkgs.runCommand "os103-${profile}" {
          nativeBuildInputs = [ pkgs.e2fsprogs.bin ];
        } ''
          mkdir -p "$out"
          cp -L ${top}/kernel "$out/Image"
          cp -L ${top}/initrd "$out/initrd"
          cp ${manifest} "$out/manifest.json"
          cp --sparse=always ${root} "$out/root.raw"
          chmod u+w "$out/root.raw"
          truncate -s +2G "$out/root.raw"
          resize2fs -f "$out/root.raw"
          e2fsck -fn "$out/root.raw"
          debugfs -R "stat ${top}/init" "$out/root.raw" 2>&1 | grep 'Inode:'
          cd "$out"
          sha256sum Image initrd manifest.json root.raw > SHA256SUMS
        '';
    in {
      nixosConfigurations = {
        sparkProbe = probe;
        sparkCosmic = cosmic;
        sparkBranding = branded;
        sparkCatalog = catalog;
        sparkInput = full;
      };
      packages.${system} = {
        probe = bundle "probe" probe;
        cosmic = bundle "cosmic" cosmic;
      };
      originalTarget = upstream.nixosConfigurations.target-probe.pkgs.stdenv.hostPlatform.system;
    };
}
