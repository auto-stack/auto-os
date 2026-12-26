#!/bin/sh
# OS-125 V-02. Capture both streams as files before logging to the serial port.
set -eu
[ "$#" -eq 1 ] || { echo "usage: sh native.sh /path/to/hello-ac.elf" >&2; exit 2; }
elf=$1
case "$elf" in /*) ;; *) elf="$PWD/$elf" ;; esac
[ -f "$elf" ] && [ -x "$elf" ] || { echo "OS125_NATIVE missing executable: $elf" >&2; exit 1; }
tmp=$(mktemp -d "${TMPDIR:-/tmp}/os125-native.XXXXXX")
trap 'rm -f "$tmp/out" "$tmp/err"; rmdir "$tmp"' EXIT

hex() {
    # Keep od's status separate from tr's. Command substitution on raw
    # output would silently drop trailing newlines and NULs.
    words=$(od -An -v -tx1 "$1") || return 1
    # BusyBox tr may interpret POSIX character classes as literal letters.
    printf '%s' "$words" | tr -d ' \t\r\n'
}

rc=0
"$elf" >"$tmp/out" 2>"$tmp/err" || rc=$?
out=$(hex "$tmp/out")
err=$(hex "$tmp/err")
printf 'OS125_NATIVE rc=%s stdout_hex=%s stderr_hex=%s\n' "$rc" "$out" "$err"
if [ "$rc" -ne 0 ] || [ "$out" != 48656c6c6f2c20776f726c64210a ] || [ -n "$err" ]; then
    echo OS125_NATIVE_FAIL >&2
    exit 1
fi
echo OS125_NATIVE_PASS
