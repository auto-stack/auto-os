# Run as the regular guest user in a COSMIC terminal. Optional PID is Counter.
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

[[ $# == 1 && $1 =~ ^[1-9][0-9]*$ ]]
proc="/proc/$1"
[[ -O $proc && $proc/exe -ef /etc/os103/counter ]]
if grep -zq '^DISPLAY=' "$proc/environ"; then exit 1; fi
grep -zFxq "WAYLAND_DISPLAY=$WAYLAND_DISPLAY" "$proc/environ"
readelf -h "$proc/exe" | grep -E 'Machine:.*AArch64'
sha256sum "$proc/exe"
# ss often prints '*' for both client names. Pair the two kernel socket
# inodes and check the compositor PID on the named server side.
ss -xHnp | awk -v path="$socket" -v app="pid=$1," -v server="pid=$comp," '
  $2 == "ESTAB" && index($0, app) {client[$6, $8]=$0}
  $2 == "ESTAB" && $5 == path && index($0, server) {peer[$8, $6]=$0}
  END {
    for (key in client) if (key in peer) {print client[key]; print peer[key]; seen=1}
    exit !seen
  }'
awk '$6 ~ /^\/.*\.so(\.|$)/ {print $6}' "$proc/maps" | sort -u
