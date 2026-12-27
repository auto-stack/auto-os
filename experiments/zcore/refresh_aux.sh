#!/usr/bin/env bash
# Update guest helpers on a private copy. Never replace the source or an output.
# Usage: bash refresh_aux.sh source.img NEW.img compositor=/tmp/compositor ...
# Preparation tool. Like pack_aux.sh this requires the host dev xtask build.
set -euo pipefail
: "${Z:?zCore checkout}"
[[ $(git -C "$Z" rev-parse HEAD) == 8de51f4ee053bcaaf435897febf648bcb4d45479 ]]
[[ $# -ge 3 ]] || { echo "expected source.img NEW.img name=ELF ..." >&2; exit 2; }
src=$1
dest=$2
shift 2
[[ -f $src && ! -L $src && ! -e $dest && ! -L $dest ]]
declare -A seen=()
for spec in "$@"; do
    name=${spec%%=*}
    file=${spec#*=}
    [[ $spec == *=* && $name =~ ^(compositor|session|adopt-dyn|diag-[a-zA-Z0-9._-]+)$ ]]
    [[ ! ${seen[$name]+present} && -f $file && ! -L $file ]]
    seen[$name]=1
    printf 'refresh /bin/%s\n' "$name"
    sha256sum -- "$file"
done
tmp=$(mktemp -d -- "$(dirname -- "$dest")/.refresh.XXXXXXXX")
trap 'rm -f -- "$tmp"/{tool,guest.img}; rmdir -- "$tmp"' EXIT
libs=()
for path in "$Z"/target/debug/build/*/*/out; do libs+=(-L "dependency=$path"); done
for name in rcore_fs rcore_fs_sfs; do
    files=("$Z"/target/debug/build/*/*/out/lib"$name"-*.rlib)
    [[ ${#files[@]} == 1 && -f ${files[0]} ]]
    libs+=(-L "crate=${files[0]%/*}" --extern "$name")
done
rustc --edition=2021 "${libs[@]}" "$(dirname -- "$0")/refresh_aux.rs" -o "$tmp/tool"
before=$(sha256sum -- "$src")
cp --reflink=auto -- "$src" "$tmp/guest.img"
chmod u+w -- "$tmp/guest.img"
"$tmp/tool" "$src" "$tmp/guest.img" "$@"
[[ $(sha256sum -- "$src") == "$before" ]]
printf '%s\n' "$before"
mv -nT -- "$tmp/guest.img" "$dest"
[[ ! -e $tmp/guest.img ]]
sha256sum -- "$dest"
