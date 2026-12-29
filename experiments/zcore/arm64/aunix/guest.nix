{ pkgs, ... }:
{
  # OS-103's witness checks the system path, architecture and fresh root.
  imports = [ ./os103.nix ];
  systemd.services.os153-native = {
    wantedBy = [ "multi-user.target" ];
    requires = [ "os103-witness.service" "dev-vdb.device" ];
    after = [ "os103-witness.service" "dev-vdb.device" ];
    path = [ pkgs.coreutils pkgs.util-linux pkgs.gnused pkgs.systemd ];
    serviceConfig.Type = "oneshot";
    script = ''
      set -euo pipefail
      exec > /dev/ttyAMA0 2>&1
      trap 'systemctl --no-block poweroff' EXIT
      nonce=$(sed -n 's/.* os153=\([0-9a-f]*\).*/\1/p' /proc/cmdline)
      [[ "$nonce" =~ ^[0-9a-f]{32}$ ]]
      test "$(findmnt -no SOURCE /)" = /dev/vda
      test "$(od -An -tu2 -j18 -N2 /proc/1/exe)" -eq 183
      test "$(blockdev --getro /dev/vdb)" = 1
      mkdir /run/os153
      mount -t ext4 -o ro,noload,nodev,nosuid /dev/vdb /run/os153
      cd /run/os153
      test "$(findmnt -no SOURCE --target .)" = /dev/vdb
      [[ ",$(findmnt -no OPTIONS --target .)," == *,ro,* ]]
      printf '\nOS153_AUNIX nonce=%s root=/dev/vda payload=/dev/vdb ro=1 pid1_machine=183\n' "$nonce"
      printf 'OS153_MEDIA supervise_sha256=%s hello_sha256=%s\n' \
        "$(sha256sum bin/supervise | cut -d' ' -f1)" "$(sha256sum bin/hello-ac.elf | cut -d' ' -f1)"
      ./bin/supervise "$nonce" linux
    '';
  };
}
