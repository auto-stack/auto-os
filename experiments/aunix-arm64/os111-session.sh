# OS-111 guest session verifier for /etc/os111/* and /etc/os103/counter.
# Usage:
#   os111-session                     # verify COSMIC Wayland session only
#   os111-session <pid> [expected_exe] [rq_socket_path]
set -euo pipefail
export LC_ALL=C
[[ $(uname -m) == aarch64 && $(id -un) == observer ]]
[[ $(findmnt -no SOURCE /) == /dev/vda ]]
grep -Eo 'os103\.round=[0-9a-f]{24}\b' /proc/cmdline
cat /proc/sys/kernel/random/boot_id
readlink -f /run/current-system
systemctl --failed --no-pager
login=$(loginctl show-session "${XDG_SESSION_ID:?}" -p Type -p Desktop -p Active -p Remote)
printf '%s\n' "$login"
grep -Fxq Type=wayland <<<"$login"
grep -Fxq Active=yes <<<"$login"
grep -Fxq Remote=no <<<"$login"
grep -Fixq Desktop=cosmic <<<"$login"
[[ ${WAYLAND_DISPLAY:?} =~ ^wayland-[0-9]+$ && ${XDG_RUNTIME_DIR:?} == /run/user/"$UID" ]]
socket="$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY"
[[ -S $socket && -O $socket ]]
listener=$(ss -xlHnp | awk -v path="$socket" '$5 == path {print}')
[[ $listener =~ pid=([0-9]+), ]]
comp=${BASH_REMATCH[1]}
compositor=$(readlink -f "/proc/$comp/exe")
[[ ${compositor##*/} =~ ^\.?cosmic-comp(-wrapped)?$ ]]
printf 'listener=%s compositor=%s\n' "$listener" "$compositor"
env -u DISPLAY -u WAYLAND_SOCKET wayland-info | grep -E 'wl_compositor|xdg_wm_base|wl_seat'
if (( $# == 0 )); then exit 0; fi

pid="$1"
[[ $pid =~ ^[1-9][0-9]*$ ]]
proc="/proc/$pid"
[[ -O $proc ]]
exe=$(readlink -f "$proc/exe")
printf 'target_pid=%s target_exe=%s\n' "$pid" "$exe"
case "$exe" in
  /etc/os111/raw/*|/etc/os103/counter|/nix/store/*) ;;
  *) echo "unexpected executable path: $exe" >&2; exit 1 ;;
esac
if (( $# >= 2 )) && [[ -n $2 ]]; then
  [[ $exe == "$(readlink -f "$2")" ]]
fi
if grep -zq '^DISPLAY=' "$proc/environ"; then
  echo "DISPLAY must be unset for pure Wayland guest process" >&2
  exit 1
fi
grep -zFxq "WAYLAND_DISPLAY=$WAYLAND_DISPLAY" "$proc/environ"
readelf -h "$proc/exe" | grep -E 'Machine:.*AArch64'
readelf -l "$proc/exe" | grep -E 'interpreter' || true
sha256sum "$proc/exe"
if (( $# >= 3 )) && [[ -n $3 ]]; then
  rq_sock="$3"
  [[ $rq_sock == "$XDG_RUNTIME_DIR"/autoos-rq/* && -S $rq_sock && -O $rq_sock ]]
  ss -xlHnp | awk -v path="$rq_sock" '$5 == path {print; seen=1} END {exit !seen}'
  printf 'rq_sock_ok=%s\n' "$rq_sock"
else
  ss -xHnp | awk -v path="$socket" -v app="pid=$pid," -v server="pid=$comp," '
    $2 == "ESTAB" && index($0, app) {client[$6, $8]=$0}
    $2 == "ESTAB" && $5 == path && index($0, server) {peer[$8, $6]=$0}
    END {
      for (key in client) if (key in peer) {print client[key]; print peer[key]; seen=1}
      exit !seen
    }'
fi
awk '$6 ~ /\.so(\.|$)/ {print $6}' "$proc/maps" | sort -u
