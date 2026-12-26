#!/usr/bin/env bash
# Activate ESP-IDF v5.5.2 first. Use a fresh external directory for a new profile.
set -euo pipefail
cd "$(dirname "$0")"
out=$(realpath -m "${1:?provide an external output directory}")
case "$out/" in "$(git rev-parse --show-toplevel)/"*) echo "output inside checkout" >&2; exit 2;; esac
export IDF_COMPONENT_MANAGER=0
mkdir -p "$out"
idf=(idf.py -B "$out/build" -D "SDKCONFIG=$out/sdkconfig")
if [[ ! -e $out/build ]]; then
    "${idf[@]}" set-target esp32s3
fi
"${idf[@]}" build
while read -r setting; do
    grep -Fxq "$setting" "$out/sdkconfig" || { echo "missing $setting" >&2; exit 1; }
done < sdkconfig.defaults
