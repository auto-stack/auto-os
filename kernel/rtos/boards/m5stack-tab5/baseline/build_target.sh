#!/usr/bin/env bash
# Multi-target ESP-IDF v5.5.2 FreeRTOS unicore control builder (esp32p4, esp32c6, esp32c3, esp32s3).
set -euo pipefail
cd "$(dirname "$0")"
target=${1:?provide target: esp32p4|esp32c6|esp32c3|esp32s3}
out=$(realpath -m "${2:?provide an external output directory}")
case "$out/" in "$(git rev-parse --show-toplevel)/"*) echo "output inside checkout" >&2; exit 2;; esac
defaults="sdkconfig.$target"
if [[ "$target" == "esp32s3" ]]; then
    defaults="sdkconfig.defaults"
fi
test -f "$defaults"
export IDF_COMPONENT_MANAGER=0
mkdir -p "$out"
idf=(idf.py -B "$out/build" -D "SDKCONFIG=$out/sdkconfig" -D "SDKCONFIG_DEFAULTS=$PWD/$defaults")
if [[ ! -e $out/build ]]; then
    "${idf[@]}" set-target "$target"
fi
"${idf[@]}" build
while read -r setting; do
    [[ -z "$setting" ]] && continue
    grep -Fxq "$setting" "$out/sdkconfig" || { echo "missing $setting in $target" >&2; exit 1; }
done < "$defaults"
