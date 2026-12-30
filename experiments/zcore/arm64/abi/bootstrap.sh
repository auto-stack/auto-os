#!/bin/bash
# Explicit copy, no links to the retired worktree or to PLAN-153.
set -euo pipefail
umask 077
p=$HOME/autostack/plan-artifacts/plan-156/auto-os
a=$HOME/autostack/plan-artifacts/plan-153/auto-os
[[ $(realpath -e "$p") == "$p" && -O $p && $(stat -c %a "$p") == 700 ]]
cd "$p"
mkdir -p home tmp logs src
for name in tools cargo rustup root-nix; do
  test ! -e "$name"
  cp -a --reflink=auto "$a/$name" .
done
sed -i "s|$a/|$p/|g" tools/usr/bin/aarch64-linux-musl-gcc tools/usr/lib/aarch64-linux-musl/musl-gcc.specs
git clone --no-hardlinks "$a/src/upstream" src/upstream
git -C src/upstream checkout --detach 8de51f4ee053bcaaf435897febf648bcb4d45479
cp "$a/sfs/pack" pack
cp "$a/aunix-inventory/path-info.json" nix-closure.json
