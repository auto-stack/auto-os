#!/usr/bin/env bash
# OS-103 Spark runner for a verified, unpacked Ubuntu tool set.
set -euo pipefail
umask 077
P="${ARM64_GUEST_SCOPE:-$HOME/autostack/plan-artifacts/plan-103/auto-os}"
ARTIFACTS_ROOT="$(realpath -e "$HOME/autostack/plan-artifacts")"
[[ "$P" == "$ARTIFACTS_ROOT/"* && "$(realpath -e "$P")" == "$P" && -O $P && $(stat -c %a "$P") == 700 ]]
[[ $PWD == "$(git rev-parse --show-toplevel)" && -f scripts/probe_arm64_guest.py ]]
for dir in tools home root-nix tmp; do
    [[ "$(realpath -e "$P/$dir")" == "$P/$dir" && -O $P/$dir && -d $P/$dir ]]
done
export TMPDIR="$P" PATH="$P/tools/usr/bin:/usr/bin:/bin"
export LD_LIBRARY_PATH="$P/tools/usr/lib/aarch64-linux-gnu"
export QEMU_MODULE_DIR="$LD_LIBRARY_PATH/qemu"
export NIX_SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt
base=(--ro-bind /usr /usr --ro-bind /etc /etc --ro-bind /lib /lib --ro-bind /bin /bin
      --dev /dev --proc /proc --die-with-parent)
case "${1:-}" in
    nix)
        shift
        # Bind only the explicitly verified export. No access to the host home.
        [[ ${F:?set F to the verified export} == "$P/"* && ${F%/*} == "$P" ]]
        [[ "$(realpath -e "$F")" == "$F" && -f $F/source.json && -f $F/flake.lock ]]
        [[ -d $P/root-nix/var/nix && -x $P/tools/usr/bin/bash-static ]]
        exec bwrap "${base[@]}" --unshare-pid --ro-bind /run/systemd/resolve /run/systemd/resolve \
            --ro-bind "$P/tools" "$P/tools" --ro-bind "$F" "$F" --bind "$P/root-nix" /nix \
            --bind "$P/home" "$P/home" --bind "$P/tmp" /tmp --chdir /tmp \
            --setenv HOME "$P/home" --setenv TMPDIR /tmp --setenv XDG_CACHE_HOME "$P/home/.cache" \
            -- "$P/tools/usr/bin/nix" --extra-experimental-features 'nix-command flakes' \
            --option sandbox-paths "/bin/sh=$P/tools/usr/bin/bash-static" --max-jobs 2 --cores 3 "$@"
        ;;
    check|kvm|run)
        [[ -x $P/tools/usr/bin/qemu-system-aarch64 && -x $P/tools/usr/bin/qemu-img ]]
        display=()
        if [[ $1 == run && ${2:-} == --profile && ${3:-} == cosmic ]]; then
            [[ ${DISPLAY:-} =~ ^:[0-9]+(\.[0-9]+)?$ && -r ${XAUTHORITY:-} ]]
            # GTK is the local VM console. Never pass the socket into the guest.
            display=(--ro-bind /tmp/.X11-unix /tmp/.X11-unix --ro-bind "$XAUTHORITY" "$XAUTHORITY"
                     --setenv GDK_BACKEND x11 --setenv NO_AT_BRIDGE 1)
        fi
        exec bwrap "${base[@]}" --dev-bind /dev/kvm /dev/kvm --ro-bind "$PWD" "$PWD" --chdir "$PWD" \
            --bind "$P" "$P" --ro-bind "$P/root-nix" /nix --ro-bind "$P/root-nix" "$P/root-nix" \
            --setenv ARM64_GUEST_SCOPE "$P" \
            --tmpfs /tmp "${display[@]}" -- python3 -B scripts/probe_arm64_guest.py "$@"
        ;;
    *) echo "expected nix, check, kvm or run" >&2; exit 2 ;;
esac
