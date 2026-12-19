{ config, lib, pkgs, ... }:
let
  desktop = config.services.desktopManager.cosmic.enable;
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
  environment.systemPackages = lib.optionals desktop [
    pkgs.wayland-utils pkgs.mesa-demos pkgs.binutils pkgs.pciutils pkgs.iproute2
    (pkgs.writeShellScriptBin "os103-session" (builtins.readFile ./session.sh))
  ];
  environment.etc = lib.mkIf (desktop && builtins.pathExists ./counter) {
    "os103/counter" = { source = ./counter; mode = "0555"; };
  };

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
