#!/usr/bin/env bash
# Stage the supervisor and controls next to one previously verified Auto ELF.
set -euo pipefail
umask 077
export LC_ALL=C
[[ $# -eq 2 ]] || { echo "usage: bash $0 hello-ac.elf NEW_STAGE" >&2; exit 2; }
src=$(realpath -e "$(dirname "$0")")
elf=$(realpath -e "$1")
[[ -f $elf && ! -L $1 && ${elf##*/} == hello-ac.elf ]]
scope=$HOME/autostack/plan-artifacts/plan-153/auto-os
[[ $(realpath -e "$scope") == "$scope" && -O $scope && $(stat -c %a "$scope") == 700 ]]
out=$2
[[ $elf == "$scope/"* && $out == "$scope/"* && $(realpath -m "$out") == "$out" ]]
mkdir -m 700 -- "$out"
cd "$out"
mkdir -m 755 bin dev tmp
export TMPDIR="$PWD"
install -m 0555 "$elf" bin/hello-ac.elf
cmp "$elf" bin/hello-ac.elf
sha256sum "$src"/{supervise.c,sha256.h,negative.S,build.sh}
gcc --version
ld.bfd --version
[[ $(gcc -dumpmachine) == aarch64-linux-gnu ]]
base=$(readelf -lW bin/hello-ac.elf | awk '$1=="LOAD" && !seen++ {print $3}')
[[ $base =~ ^0x[0-9a-f]+$ ]]
flags=(-g -O0 -ffile-prefix-map="$src"=native -ffile-prefix-map="$PWD"=. -fuse-ld=bfd
       -nostdlib -Wl,--build-id=none,-z,max-page-size=4096)
hello=$(sha256sum bin/hello-ac.elf)
pins=("-DHELLO_SHA=\"${hello%% *}\"")
set -x
for name in extra stderr exit7 fault; do
    gcc "${flags[@]}" -static -no-pie "-Wl,-Ttext-segment=$base" "-D${name^^}" \
        "$src/negative.S" -o "bin/$name"
    actual=$(sha256sum "bin/$name")
    pins+=("-D${name^^}_SHA=\"${actual%% *}\"")
done
gcc "${flags[@]}" -std=c11 -Wall -Wextra -Werror -ffreestanding -fPIE -static-pie \
    -fno-stack-protector -fno-asynchronous-unwind-tables -mgeneral-regs-only \
    "${pins[@]}" "$src/supervise.c" -o bin/supervise
set +x
chmod 0555 bin/*
for file in bin/*; do
    readelf -hlWr "$file"
    if readelf -lWr "$file" | grep -E 'INTERP|R_AARCH64'; then
        echo "unexpected interpreter or relocation in $file" >&2
        exit 1
    fi
done
sha256sum bin/*
