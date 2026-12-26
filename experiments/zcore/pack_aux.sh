#!/usr/bin/env bash
# Extract the pinned xtask serializer and use its host dependencies in isolation.
# The xtask binary itself has a compile-time PROJECT_DIR.
set -euo pipefail
: "${Z:?zCore checkout}"
[[ $(git -C "$Z" rev-parse HEAD) == 8de51f4ee053bcaaf435897febf648bcb4d45479 ]]
src=$(realpath -e -- "${1:?rootfs tree}")
dest=${2:?new output .img}
[[ -d $src && ! -e $dest && ! -L $dest ]]
tmp=$(mktemp -d)
trap 'rm -f -- "$tmp"/{pack.rs,pack}; rmdir -- "$tmp"' EXIT
{
    echo 'use std::{fs, path::Path};'
    sed -n '/^fn fuse(/,$p' "$Z/xtask/src/linux/image.rs"
    echo 'fn main() { fuse(std::env::args_os().nth(1).unwrap(), std::env::args_os().nth(2).unwrap()); }'
} > "$tmp/pack.rs"
libs=()
for path in "$Z"/target/debug/build/*/*/out; do libs+=(-L "dependency=$path"); done
for name in rcore_fs rcore_fs_sfs rcore_fs_fuse; do
    files=("$Z"/target/debug/build/*/*/out/lib"$name"-*.rlib)
    [[ ${#files[@]} == 1 && -f ${files[0]} ]]
    libs+=(-L "crate=${files[0]%/*}" --extern "$name")
done
rustc --edition=2021 "${libs[@]}" "$tmp/pack.rs" -o "$tmp/pack"
"$tmp/pack" "$src" "$dest"
qemu-img resize -f raw "$dest" +5M
sha256sum "$dest"
