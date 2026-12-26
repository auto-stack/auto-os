#!/bin/sh
# OS-125 V-03. Probe the real D06 launcher with the installed release identity.
set -eu
R=${R:-/opt/autoos}
packages="$R/share/autoos/packages"
release="$R/share/autoos/releases/counter.release.json"
launcher="$R/bin/ui-desktop"
export AUTO_OS_RQHOST_LAUNCHER="$R/libexec/autoos/tools-checked-av/bin/auto-ui-tool"
tmp=$(mktemp -d "${TMPDIR:-/tmp}/os125-verify.XXXXXX")
trap 'rm -rf "$tmp"' EXIT

fail() {
    echo "OS125_VERIFY_FAIL $*" >&2
    exit 1
}

preflight() {
    mode=$1
    root=$2
    rc=0
    set -- "$launcher" --launch-installed counter --render-mode "$mode" \
        --packages-root "$root" --release-manifest "$release" --verify-only
    # Only for an external Linux preflight with an older system libc.
    # In the guest leave GNU_ROOT unset and use the ELF's own interpreter.
    if [ -n "${GNU_ROOT:-}" ]; then
        set -- "$GNU_ROOT/lib64/ld-linux-x86-64.so.2" \
            --library-path "$GNU_ROOT/opt/autoos-gnu/lib" "$@"
    fi
    "$@" >"$tmp/log" 2>&1 || rc=$?
    cat "$tmp/log"
    if grep -E 'spawned|child_pid=' "$tmp/log" >/dev/null; then
        fail "unexpected spawn during preflight"
    fi
}

for mode in independent rq; do
    preflight "$mode" "$packages"
    [ "$rc" -eq 0 ] || fail "mode=$mode rc=$rc"
    grep -F '[auto-os-launch] verified launcher_pid=' "$tmp/log" >/dev/null &&
        grep -F "app_id=counter render_mode=$mode target=" "$tmp/log" >/dev/null ||
        fail "missing verified record for $mode"
    echo "OS125_VERIFY mode=$mode rc=0"
done

# Only the private copy is writable. This byte is beyond the launcher's
# 20-byte ELF header check and is nonzero in the frozen D06 r05 binary.
mkdir "$tmp/packages"
cp -R "$packages/counter" "$tmp/packages/"
chmod -R u+w "$tmp/packages/counter"
copy="$tmp/packages/counter/bin/autonix-counter"
printf '\000' | dd of="$copy" bs=1 seek=64 count=1 conv=notrunc 2>"$tmp/dd.log"
preflight rq "$tmp/packages"
[ "$rc" -eq 1 ] || fail "bad copy returned rc=$rc"
grep -F 'linux_pkg.elf: elf_sha256 mismatch' "$tmp/log" >/dev/null ||
    fail "bad copy did not fail the ELF digest check"
echo "OS125_VERIFY bad_digest=rejected rc=$rc"
echo OS125_VERIFY_PASS
