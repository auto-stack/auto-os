#!/bin/sh
# Non-login session. Device setup and package installation stay in guest-init.
set -eu
umask 077
[ "$(id -u)" = 1000 ] && [ "$(id -g)" = 1000 ] || exit 1
unset DISPLAY USERPROFILE AUTOOS_UI_STATE_PATH
export HOME=/home/auto USER=auto LOGNAME=auto SHELL=/bin/sh
export PATH=/opt/autoos-tests:/usr/local/bin:/usr/bin:/bin
export XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY=/run/k03b/wayland-0
export XDG_CONFIG_HOME="$HOME/.config" XDG_DATA_HOME="$HOME/.local/share" XDG_CACHE_HOME="$HOME/.cache"
export AUTOOS_CONFIG_ROOT="$XDG_CONFIG_HOME/autoos" AUTOOS_BACK_PORT=17701
export AUTOOS_DAEMON=http://127.0.0.1:17701
export AUTO_OS_ROOT=/opt/k03b/os AUTO_OS_ICON_ROOT=/opt/k03b/icons
export AUTOOS_THEME_PACKAGE_DIR=/opt/k03b/themes
export AUTO_VM_WINDOW=1250x760 K03B_APP_WINDOW=850x550
sw=/run/current-system/sw
export AUTO_UI_TOOL_BIN="$sw/libexec/autoos/tools-checked-av/bin/auto-ui-tool"
export AUTO_OS_RQHOST_LAUNCHER="$AUTO_UI_TOOL_BIN" AUTO_DESKTOP_RQHOST=0
export LAUNCHER_APP_DIR="$sw/share/applications" AUTO_OUTPROC_STDERR=1 AUTO030_TRACE=1
run=$XDG_RUNTIME_DIR
ipc=$run/autoos-rq
[ ! -L "$run" ] && [ "$(stat -c %u:%g:%a "$run")" = 1000:1000:700 ] || exit 1
[ -S "$WAYLAND_DISPLAY" ]
cd "$HOME"
mkdir -p "$AUTOOS_CONFIG_ROOT" "$XDG_DATA_HOME" "$XDG_CACHE_HOME"
echo "K03B_USER $(id) home=$HOME runtime=$run"
ls -ldn "$HOME" "$run" "$WAYLAND_DISPLAY"

# Keep the Alpine supervisor on musl. Only the managed children inherit glibc.
launch() {
    role=$1
    shift
    (
        . /opt/autoos-gnu/env.sh
        exec "$@"
    ) >"$run/$role.log" 2>&1 &
    child=$!
    echo "$child" >"$run/$role.pid"
    echo "K03B_START role=$role pid=$child"
}

# The pinned D06 host writes its serving line, then an adopt line for each
# client. Compare the complete idle transcript after wait to avoid racing a
# late adoption. Missing, truncated and unfamiliar logs cannot establish idle.
idle_host() {
    printf '%s\n' '[rqhost] serving on autodesk-rqhost' | cmp -s - "$run/rq.log"
}

reap() {
    local role=$1 pid=$2 status=0 requested=0 i=0
    [ -n "$pid" ] || return 0
    if [ "$role" = rq ] && ! idle_host; then
        # A final window close and the desktop close may arrive together.
        while kill -0 "$pid" 2>/dev/null && [ "$i" -lt 2 ]; do
            sleep 1
            i=$((i+1))
        done
        i=0
    fi
    if kill -0 "$pid" 2>/dev/null; then
        kill -TERM "$pid" && requested=1
        while kill -0 "$pid" 2>/dev/null && [ "$i" -lt 3 ]; do
            sleep 1
            i=$((i+1))
        done
        if kill -0 "$pid" 2>/dev/null; then
            echo "K03B_KILL role=$role pid=$pid"
            kill -KILL "$pid"
            result=1
        fi
    fi
    wait "$pid" || status=$?
    echo "$status" >"$run/$role.rc"
    echo "K03B_WAIT role=$role pid=$pid rc=$status term=$requested"
    [ ! -d "/proc/$pid" ] || result=1
    case "$role:$requested:$status" in
        config:1:143|desktop:0:0) ;;
        rq:1:143)
            if idle_host; then
                echo K03B_RQ_IDLE_STOP
            else
                echo K03B_RQ_UNEXPECTED_TERM
                result=1
            fi ;;
        rq:0:0)
            grep -Fq '[rqhost] adopt ' "$run/rq.log" &&
                grep -Fq '[rqhost] first frame ' "$run/rq.log" || result=1 ;;
        *) result=1 ;;
    esac
}

finish() {
    result=$?
    trap - EXIT HUP INT TERM
    set +e
    reap desktop "$desktop"
    reap rq "$rq"
    reap config "$config"
    ps -o pid,ppid,args
    if ps -o args | grep -qE '^/(run/current-system/sw/|opt/k03/bin/|opt/k03b/k03b-desktop)'; then
        echo K03B_REMAINING_CLIENTS
        result=1
    fi
    if [ "$result" = 0 ] && [ -d "$ipc" ] && [ ! -L "$ipc" ]; then
        for f in "$ipc"/autodesk-*.sock; do
            if [ -S "$f" ]; then rm "$f" || result=1; fi
        done
        rm -f "$ipc/autodesk-rqhost-lock.lock" || result=1
        rmdir "$ipc" || result=1
    fi
    if [ "$result" != 0 ]; then
        echo "K03B_USER_FAIL stage=$stage"
        for f in "$run"/*.log; do echo "$f"; tail -20 "$f"; done
    fi
    exit "$result"
}

config=
rq=
desktop=
stage=config
trap finish EXIT
trap 'exit 1' HUP INT TERM
launch config "$sw/libexec/autoos/bin/auto-os-config-back-server"
config=$child
i=0
until [ "$(wget -q -T 2 -O - "$AUTOOS_DAEMON/api/health" 2>>"$run/health.log")" = '{"ok":true}' ]; do
    kill -0 "$config"
    [ "$i" -lt 5 ]
    sleep 1
    i=$((i+1))
done
echo "K03B_CONFIG pid=$config health=ok"

stage=rq
launch rq "$AUTO_UI_TOOL_BIN" rqhost
rq=$child
i=0
until [ -S "$ipc/autodesk-rqhost.sock" ]; do
    kill -0 "$rq"
    [ "$i" -lt 5 ]
    sleep 1
    i=$((i+1))
done
ls -ln "$ipc"
stage=desktop
if [ -x /opt/k03b/k03b-desktop ]; then
    echo K03B_DESKTOP_MODE=installed
    launch desktop /opt/k03b/k03b-desktop
elif [ ! -e /opt/k03b/k03b-desktop ] && [ -f /opt/k03/shell.sha256 ] && [ -x /opt/k03/bin/k03-shell ]; then
    echo K03B_DESKTOP_MODE=control
    export AUTO_UI_TOOL_BIN=/opt/k03/bin/k03-shell
    launch desktop "$sw/bin/ui-desktop" --apps-dir "$AUTO_OS_ROOT/apps"
else
    exit 1
fi
desktop=$child
echo "K03B_SESSION desktop=$desktop rq=$rq config=$config"
# A spawn receipt is not evidence of a visible desktop. Check the screen,
# close all windows, then request collection with touch /run/user/1000/stop.
while [ ! -f "$run/stop" ]; do
    kill -0 "$config"
    if ! kill -0 "$desktop" 2>/dev/null; then break; fi
    sleep 1
done
