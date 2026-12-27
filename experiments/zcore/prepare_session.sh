#!/usr/bin/env bash
# Linux x86_64, explicit debug preparation only. No kernel build, image or guest.
#   bash prepare_session.sh "$O/staged-replay" "$O/combined-replay"
#   bash pack_aux.sh "$O/combined-replay" "$O/combined-replay.img"
#   bash refresh_aux.sh "$old_image" "$new_image" session="$O/combined-replay/bin/session"
# For a full16 base also pass diag-timer=.../bin/diag-timer when updating to full19.
set -euo pipefail
export LC_ALL=C
umask 022
fail() { echo "prepare_session: $*" >&2; exit 1; }
[[ $# == 2 ]] || fail 'usage: prepare_session.sh STAGED_ROOTFS NEW_COMBINED'
[[ -d $1 && ! -L $1 && -n $2 && ! -e $2 && ! -L $2 ]] || fail 'expected staged directory and unused output'
s=$(cd -- "$(dirname -- "$0")" && pwd -P)
k1=$(cd -- "$s/../starryos/autoos-counter" && pwd -P)
base=$(realpath -e -- "$1")
parent=$(realpath -e -- "$(dirname -- "$2")")
out=$parent/$(basename -- "$2")
[[ $out != "$base"/* && $base != / ]] || fail 'output inside input'
tmp=$(mktemp -d -- "$parent/.os127-combined.XXXXXXXX")
trap 'if [[ $tmp == "$parent"/.os127-combined.???????? && -d $tmp && ! -L $tmp ]]; then rm -rf -- "$tmp"; fi' EXIT
root=$tmp/root
cp -R --preserve=mode --reflink=auto -- "$base" "$root"

# Validate the actual copy before adding anything. The stage.sh pins cover all
# original files (including the GNU runtime), directory types, modes and names.
manifest() { find . -type f -printf '%P\0' | sort -z | xargs -0 sha256sum --; }
(
    cd "$root"
    [[ -z $(find . ! -type d ! -type f -print -quit) ]] || fail 'unexpected file type'
    manifest > "$tmp/base.sha256"
    digest=$(sha256sum < "$tmp/base.sha256")
    layout=$(find . -mindepth 1 -printf '%y %m %P\0' | sort -z | sha256sum)
    grep -Fxq "root_sha=${digest%% *}" "$s/stage.sh" || fail 'baseline checksum mismatch'
    grep -Fxq "layout_sha=${layout%% *}" "$s/stage.sh" || fail 'baseline layout mismatch'
    echo "base=${digest%% *} layout=${layout%% *}"
)
server=/usr/lib/x86_64-linux-gnu/libwayland-server.so.0
lib=opt/autoos-gnu/lib/libwayland-server.so.0
install -m644 -- "$server" "$root/$lib"
printf '%s  %s\n' \
    ce73bdce7d0953f4f045a232f5351ba386be24d3a4aa5f00149f346e4d639003 "$root/$lib" \
    4775d1ac49290e6509ae232f13ba81292c24db0ff1e4b4e9d997e9195aff746c "$k1/ipc.c" \
    9d66f73906b3157af0366638d9dab4eb6b134682b954089906a6f13bb3a099fb "$k1/supervise.c" \
    | sha256sum -c -

cd "$tmp"
gcc -dumpfullversion
sha256sum "$s/launch/session.c" "$s"/probes/{mem,mouse,timer}.c "$k1"/{ipc,supervise}.c
# GNU debug builds (-g, default -O0), with the same library search path
# as the full19 diagnostic binaries. The standalone helpers run before env setup.
common=(-std=c11 -Wall -Wextra -Werror)
dyn=(-g "-fdebug-prefix-map=$tmp=/home/visus/os127/t04" -Wl,--disable-new-dtags,-rpath,/opt/autoos-gnu/lib)
gcc "${common[@]}" "${dyn[@]}" "$k1/ipc.c" -o "$root/bin/ipc-dyn"
gcc "${common[@]}" "${dyn[@]}" "$k1/supervise.c" -o "$root/bin/adopt-dyn"
gcc "${common[@]}" "${dyn[@]}" "$s/probes/mem.c" -o "$root/bin/mem-dyn"
gcc "${common[@]}" "${dyn[@]}" "$s/launch/session.c" -o "$root/bin/session"
# Keep the freestanding static PIE recipes from the probe headers. No libc.
raw=(-Os -ffreestanding -fno-stack-protector -fPIE -nostdlib -static-pie -Wl,--build-id=none)
gcc "${common[@]}" "${raw[@]}" "$s/probes/mouse.c" -o "$root/bin/mouse"
gcc "${common[@]}" "${raw[@]}" "$s/probes/timer.c" -o "$root/bin/diag-timer"
# Mirror display/build.sh with DWARF paths normalized to the measured full19
# build. Both -fdebug-prefix-map targets are metadata only, never read/written.
(
    mkdir disp
    cd disp
    protocols=$(pkg-config --variable=pkgdatadir wayland-protocols)
    for file in stable/xdg-shell/xdg-shell unstable/xdg-decoration/xdg-decoration-unstable-v1; do
        wayland-scanner server-header "$protocols/$file.xml" "${file##*/}.h"
        wayland-scanner private-code "$protocols/$file.xml" "${file##*/}.c"
        sha256sum "$protocols/$file.xml"
    done
    gcc -g -Og -Wall -Wextra -Werror -Wno-unused-parameter -std=c11 -I. \
        "-fdebug-prefix-map=$PWD=/home/visus/os127/t04/disp" \
        "$s/display/compositor.c" xdg-shell.c xdg-decoration-unstable-v1.c \
        $(pkg-config --cflags --libs wayland-server) -o "$root/bin/compositor"
    sha256sum "$s/display/compositor.c"
)

(
    cd "$root"
    sha256sum --quiet -c "$tmp/base.sha256"
    sha256sum bin/{adopt-dyn,compositor,diag-timer,ipc-dyn,mem-dyn,mouse,session} "$lib"
    digest=$(manifest | sha256sum)
    echo "combined=${digest%% *}"
)
mv -nT -- "$root" "$out"
[[ ! -e $root ]] || fail 'output appeared during preparation'
echo "OS127_SESSION_READY $out"
