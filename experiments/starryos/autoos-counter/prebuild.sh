#!/usr/bin/env bash
# The TGOSKits runner recreates its rootfs from the base on each build.
set -euo pipefail
: "${STARRY_WORKSPACE:?}" "${STARRY_APP_DIR:?}" "${STARRY_OVERLAY_DIR:?}"
: "${OS125_INPUTS:?}" "${OS125_GNU:?}" "${OS125_RUN:?}"
[[ $STARRY_ARCH == x86_64 && $OS125_RUN =~ ^[A-Za-z0-9._-]+$ ]]
[[ $(git -C "$STARRY_WORKSPACE" rev-parse HEAD) == 79fe50912188a2067acfe85d2a0b1c706cb39c96 ]]
app=$STARRY_APP_DIR
out=$STARRY_OVERLAY_DIR
tests=$out/opt/autoos-tests
root=$out/opt/autoos
install -d -m 0700 "$STARRY_WORKSPACE/target/os125"
# Hash the manifest itself before following any relative paths in it.
(cd "$OS125_INPUTS"
 echo '5cd05abed2978d7981d55e54593fb75aaa3fa51f51ce7a3637673d7a9d85972e  SHA256SUMS' | sha256sum -c -
 cd payload && sha256sum -c ../SHA256SUMS)
STARRY_APP_DIR="$STARRY_WORKSPACE/apps/starry/wayland" \
    bash "$STARRY_WORKSPACE/apps/starry/wayland/prebuild.sh"
mkdir -p "$tests" "$root"
cp -R "$OS125_GNU/." "$out/"
cp -R "$OS125_INPUTS/payload/." "$root/"
chmod 0555 "$root"/{hello-ac.elf,bin/ui-desktop,libexec/autoos/tools-checked-av/bin/auto-ui-tool,share/autoos/packages/counter/bin/autonix-counter}
install -m 0444 "$OS125_INPUTS/SHA256SUMS" "$tests/"
install -m 0555 "$app"/{guest,native,verify}.sh "$tests/"
install -D -m 0555 "$app/fc-match" "$tests/bin/fc-match"
install -m 0444 "$app/title-fonts.conf" "$tests/"
printf '%s\n' "$OS125_RUN" > "$tests/run-id"
gcc -std=c11 -g -Wall -Wextra -Werror -static "$app/ipc.c" -o "$tests/ipc"
(cd "$out" && find lib64 opt/autoos-gnu usr/local/wayland-apks -type f -print0 |
    LC_ALL=C sort -z | xargs -0 sha256sum > "$tests/deps.sha256")
cp "$tests/deps.sha256" "$STARRY_WORKSPACE/target/os125/$OS125_RUN.deps.sha256"
