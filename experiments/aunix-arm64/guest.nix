{ config, lib, pkgs, ... }:
let
  desktop = config.services.desktopManager.cosmic.enable;
  hasOs111 = desktop && builtins.pathExists ./os111-manifest.json;
  os111 = if hasOs111 then builtins.fromJSON (builtins.readFile ./os111-manifest.json) else { artifacts = {}; };
  os111LibPath = lib.makeLibraryPath [
    pkgs.glibc
    pkgs.stdenv.cc.cc.lib
    pkgs.openssl.out
    pkgs.wayland
    pkgs.libxkbcommon
    pkgs.fontconfig.lib
    pkgs.freetype
    pkgs.dbus.lib
    pkgs.libGL
    pkgs.vulkan-loader
  ];
  os111RawEtc = lib.mapAttrs' (name: art:
    lib.nameValuePair "os111/raw/${art.entry}" {
      source = ./os111/raw/${art.entry};
      mode = "0555";
    }
  ) os111.artifacts;
  os111SealedPkg = name: art:
    let
      manifest = pkgs.writeText "os111-pkg-manifest-${name}.json" (builtins.toJSON {
        schema = "auto.app/1";
        app_id = name;
        entry = art.entry;
        arch = art.arch;
        abi = art.abi;
        elf_sha256 = art.elf_sha256;
        native_libs = map (s: {
          path = s.entry;
          arch = art.arch;
          abi = art.abi;
          sha256 = s.elf_sha256;
        }) (art.sidecars or []);
      });
      copySidecars = lib.concatMapStringsSep "\n" (s: ''
        mkdir -p "$out/$(dirname "${s.entry}")"
        cp "${./os111/raw/${s.entry}}" "$out/${s.entry}"
        chmod 0555 "$out/${s.entry}"
      '') (art.sidecars or []);
    in pkgs.runCommand "os111-pkg-${name}" {} ''
      mkdir -p "$out/$(dirname "${art.entry}")"
      cp "${./os111/raw/${art.entry}}" "$out/${art.entry}"
      chmod 0555 "$out/${art.entry}"
      ${copySidecars}
      cp "${manifest}" "$out/package-manifest.json"
      chmod 0444 "$out/package-manifest.json"
    '';
  os111Wrapper = name: art:
    let
      hasSidecars = (art.sidecars or []) != [];
      rawBin = if hasSidecars
        then "${os111SealedPkg name art}/${art.entry}"
        else "/etc/os111/raw/${art.entry}";
      envVar = if art.build_kind == "spark-arm64-dev"
        then ''NIX_LD_LIBRARY_PATH="''${NIX_LD_LIBRARY_PATH:-}:${os111LibPath}"''
        else ''LD_LIBRARY_PATH="${os111LibPath}''${LD_LIBRARY_PATH:+:''${LD_LIBRARY_PATH}}"'';
    in pkgs.writeText "os111-wrap-${name}" ''
      #!/bin/sh
      set -eu
      exec env -u DISPLAY -u WAYLAND_SOCKET ${envVar} "${rawBin}" "$@"
    '';
  os111BinEtc = lib.mapAttrs' (name: art:
    lib.nameValuePair "os111/bin/${name}" {
      source = os111Wrapper name art;
      mode = "0555";
    }
  ) (lib.filterAttrs (_: art: art.wrap or false) os111.artifacts);
in {
  system.stateVersion = "26.05";
  networking.hostName = "spark-probe";
  networking.useDHCP = false;
  services.openssh.enable = false;
  boot.loader.grub.enable = false;
  boot.initrd.availableKernelModules = [ "virtio_pci" "virtio_blk" "ext4" ];
  boot.kernelModules = lib.optionals desktop [ "virtio_gpu" "virtio_input" ];
  fileSystems."/" = { device = "/dev/vda"; fsType = "ext4"; };

  # One unprivileged local account. Set the password interactively on guest
  # VT8, never through a kernel parameter, a store path or serial output.
  users.users.observer = lib.mkIf desktop { isNormalUser = true; };
  systemd.services.os103-password = lib.mkIf desktop {
    wantedBy = [ "multi-user.target" ];
    serviceConfig = {
      Type = "simple";
      TTYPath = "/dev/tty8";
      StandardInput = "tty";
      StandardOutput = "tty";
      StandardError = "tty";
      ExecStart = "${pkgs.shadow}/bin/passwd observer";
    };
  };
  environment.systemPackages = lib.optionals desktop ([
    pkgs.wayland-utils pkgs.mesa-demos pkgs.binutils pkgs.pciutils pkgs.iproute2
    pkgs.python3 pkgs.curl pkgs.xdg-utils pkgs.sqlite
    (pkgs.writeShellScriptBin "os103-session" (builtins.readFile ./session.sh))
  ] ++ lib.optionals (builtins.pathExists ./os111-session.sh) [
    (pkgs.writeShellScriptBin "os111-session" (builtins.readFile ./os111-session.sh))
  ]);
  environment.etc = lib.mkMerge [
    (lib.mkIf (desktop && builtins.pathExists ./counter) {
      "os103/counter" = { source = ./counter; mode = "0555"; };
    })
    (lib.mkIf hasOs111 {
      "os111/manifest.json" = { source = ./os111-manifest.json; mode = "0444"; };
    })
    (lib.mkIf hasOs111 os111RawEtc)
    (lib.mkIf hasOs111 os111BinEtc)
  ];

  systemd.services.os103-witness = {
    wantedBy = [ "multi-user.target" ];
    after = [ "local-fs.target" "systemd-user-sessions.service" ];
    path = [ pkgs.coreutils pkgs.util-linux pkgs.gnused pkgs.systemd ];
    serviceConfig.Type = "oneshot";
    script = ''
      set -eu
      exec > /dev/ttyAMA0 2>&1
      nonce=$(sed -n 's/.* os103.round=\([0-9a-f]*\).*/\1/p' /proc/cmdline)
      test -n "$nonce"
      test "$(findmnt -no SOURCE /)" = /dev/vda
      test "$(findmnt -no FSTYPE /)" = ext4
      test "$(od -An -tu2 -j18 -N2 /proc/1/exe)" -eq 183
      marker=/var/lib/os103-marker
      previous=empty
      if test -f "$marker"; then previous=$(cat "$marker"); fi
      echo "$nonce" > "$marker"
      sync "$marker"
      systemctl --failed --no-pager
      printf '\nOS103 %s %s %s %s %s %s\n' "$nonce" "$(uname -m)" \
        "$(readlink -f /run/current-system)" "$previous" "$(uname -r)" \
        "$(cat /proc/sys/kernel/random/boot_id)"
      ${lib.optionalString (!desktop) "systemctl --no-block poweroff"}
    '';
  };
}
