#!/usr/bin/env bash
set -euo pipefail
s=$(cd -- "$(dirname -- "$0")" && pwd)
out=${1:?new or existing isolated build directory}
mkdir -p "$out"
cd -- "$out"
protocols=$(pkg-config --variable=pkgdatadir wayland-protocols)
for file in stable/xdg-shell/xdg-shell unstable/xdg-decoration/xdg-decoration-unstable-v1; do
    wayland-scanner server-header "$protocols/$file.xml" "${file##*/}.h"
    wayland-scanner private-code "$protocols/$file.xml" "${file##*/}.c"
done
gcc -g -Og -Wall -Wextra -Werror -Wno-unused-parameter -std=c11 -I. \
    "$s/compositor.c" xdg-shell.c xdg-decoration-unstable-v1.c \
    $(pkg-config --cflags --libs wayland-server) -o compositor
readelf -d compositor | grep 'NEEDED'
sha256sum compositor "$s/compositor.c" "$s/build.sh"
