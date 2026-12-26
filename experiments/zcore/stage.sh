#!/usr/bin/env bash
# PLAN-127. Assemble the recorded x86_64 SFS source tree without building or booting.
set -euo pipefail
export LC_ALL=C
umask 022

fail() { echo "stage: $*" >&2; exit 1; }
[[ $# == 4 ]] || fail 'usage: stage.sh INPUTS GNU_REPLAY BUILDS NEW_ROOTFS'
for dir in "$1" "$1/payload" "$2" "$3" "$3/native" "$3/native/repro" "$3/probes" "$3/launch"; do
    [[ -d $dir && ! -L $dir ]] || fail "missing or linked directory $dir"
done
inputs=$(realpath -e -- "$1")
gnu=$(realpath -e -- "$2")
builds=$(realpath -e -- "$3")
[[ -n $4 && ! -e $4 && ! -L $4 ]] || fail "output already exists or invalid $4"
parent=$(realpath -e -- "$(dirname -- "$4")")
out=$parent/$(basename -- "$4")
for dir in "$inputs" "$gnu" "$builds"/{native,probes,launch}; do
    [[ $out != "$dir"/* ]] || fail "output inside source $dir"
done

payload_sha=5cd05abed2978d7981d55e54593fb75aaa3fa51f51ce7a3637673d7a9d85972e
gnu_sha=308114a79f4e02144c15d2b51acc1a3ff9a067ebe7d34621b24b0078a634df26
root_sha=56430be1f912b990cd87f70b8dad72df89195e36ae45df9bf4908b2c4ba2fe33
layout_sha=bef553d0a40965334531694d392b70adb19bffb60ed8ba2c9aec046474aa5fc1

check_tree() (
    cd -- "$1"
    special=$(find . ! -type d ! -type f -print -quit)
    [[ -z $special ]] || fail "$1 unexpected entry $special"
    count=$(find . -type f -printf x | wc -c)
    [[ $count == "$2" ]] || fail "$1 expected $2 files, found $count"
    digest=$(find . -type f -printf '%P\0' | sort -z | xargs -0 sha256sum -- | sha256sum)
    [[ ${digest%% *} == "$3" ]] || fail "$1 content mismatch ${digest%% *}"
    printf 'stage %s files=%s sha256=%s\n' "$4" "$count" "$3"
)

manifest=$inputs/SHA256SUMS
[[ -f $manifest && ! -L $manifest ]] || fail 'missing or linked SHA256SUMS'
digest=$(sha256sum < "$manifest")
[[ ${digest%% *} == "$payload_sha" ]] || fail 'SHA256SUMS mismatch'
check_tree "$inputs/payload" 7 "$payload_sha" payload
check_tree "$gnu" 337 "$gnu_sha" gnu

native=$builds/native/repro
tools=("$native/supervise" "$native"/{check-,}{extra,stderr,exit7,group7,fault}
       "$builds/probes/probe" "$builds/launch/launch")
for file in "${tools[@]}"; do
    [[ -f $file && ! -L $file ]] || fail "missing or linked probe $file"
done

tmp=$(mktemp -d -- "$parent/.os127-stage.XXXXXXXX")
trap 'if [[ $tmp == "$parent"/.os127-stage.???????? && -d $tmp && ! -L $tmp ]]; then rm -rf -- "$tmp"; fi' EXIT
cp -R --preserve=mode -- "$gnu/." "$tmp/"
mkdir -- "$tmp"/{bin,dev,etc,lib,proc,root,sys,tmp,usr}
cp -R -- "$inputs/payload" "$tmp/opt/autoos"
# Match the recorded WSL installation, including modes on the seven payload files.
find "$tmp/opt/autoos" -type f -exec chmod 755 -- {} +
install -m755 -- "$tmp/opt/autoos/hello-ac.elf" "${tools[@]}" "$tmp/bin/"
check_tree "$tmp" 358 "$root_sha" rootfs
layout=$(cd "$tmp" && find . -mindepth 1 -printf '%y %m %P\0' | sort -z | sha256sum)
[[ ${layout%% *} == "$layout_sha" ]] || fail "layout or mode mismatch ${layout%% *}"
chmod 755 "$tmp"
mv -nT -- "$tmp" "$out"
[[ ! -e $tmp ]] || fail 'output appeared during staging'
trap - EXIT
printf 'stage ready path=%s layout_sha256=%s\n' "$out" "$layout_sha"
