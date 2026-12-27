#!/bin/sh
# Source from the Starry console. Keep job ownership in this shell across
# interactive commands. Only GNU clients inherit the glibc library path.
R=/run/current-system/sw
export HOME=/root/k03 XDG_RUNTIME_DIR=/root/k03/run WAYLAND_DISPLAY=wayland-0
export XDG_CONFIG_HOME=$HOME/.config XDG_DATA_HOME=$HOME/.local/share
export AUTO_UI_TOOL_BIN=$R/libexec/autoos/tools-checked-av/bin/auto-ui-tool
export AUTO_OS_RQHOST_LAUNCHER=$AUTO_UI_TOOL_BIN AUTO_DESKTOP_RQHOST=0
export LAUNCHER_APP_DIR=$R/share/applications AUTO_OS_ROOT=$HOME/os
export AUTO_OUTPROC_STDERR=1 AUTO030_TRACE=1 SHELL=/bin/sh
export PATH=/opt/autoos-tests:$PATH
unset DISPLAY

install_session() {
    echo K03_PREP
    uname -a
    id
    [ ! -e "$R" ] && [ ! -e "$HOME" ] || return 1
    mkdir -p /run/current-system "$XDG_CONFIG_HOME" "$XDG_DATA_HOME" "$AUTO_OS_ROOT/apps" "$XDG_RUNTIME_DIR" || return 1
    chmod 700 "$XDG_RUNTIME_DIR" || return 1
    cp -R /opt/k03/sw "$R" || return 1
    (cd "$R" && sha256sum -c /opt/k03/SHA256SUMS) || return 1
    if [ -f /opt/k03/shell.sha256 ]; then
        (cd /opt/k03 && sha256sum -c shell.sha256) || return 1
    fi
    echo K03_INSTALLED
}

weston_start() {
    local apkdir=/usr/local/wayland-apks
    apk verify --no-network "$apkdir"/*/*/APKINDEX.tar.gz "$apkdir"/*/*/*.apk >/tmp/verified || return 1
    apk add --no-progress --no-network --repositories-file "$apkdir/repositories" \
        weston weston-backend-drm weston-shell-desktop weston-clients wayland-utils || return 1
    LIBSEAT_BACKEND=noop weston --backend=drm-backend.so --renderer=pixman \
        --socket="$WAYLAND_DISPLAY" --no-config --idle-time=0 --log=/tmp/weston.log >/tmp/weston.err 2>&1 &
    wm=$!
    local i=0
    until [ -S "$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY" ]; do
        if ! kill -0 "$wm" || [ "$i" -ge 45 ]; then cat /tmp/weston.*; return 1; fi
        sleep 1
        i=$((i+1))
    done
    echo "K03_WESTON pid=$wm socket=$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY"
}

gnu() {
    . /opt/autoos-gnu/env.sh
    exec "$@"
}

# A non-interactive parent waits immediately. BusyBox's interactive job
# notifications can otherwise consume a finished child's status before wait.
own() {
    local role=$1 pid rc=0
    shift
    gnu "$@" >"/tmp/$role.log" 2>&1 &
    pid=$!
    echo "$pid" >"$XDG_RUNTIME_DIR/$role.pid"
    echo "K03_START role=$role pid=$pid"
    wait "$pid" || rc=$?
    echo "$rc" >"$XDG_RUNTIME_DIR/$role.rc"
    echo "K03_WAIT role=$role pid=$pid rc=$rc"
    return "$rc"
}

desktop_start() {
    own rq "$AUTO_UI_TOOL_BIN" rqhost &
    local owner=$!
    local i=0
    until [ -S "$XDG_RUNTIME_DIR/autoos-rq/autodesk-rqhost.sock" ]; do
        if ! kill -0 "$owner" || [ "$i" -ge 5 ]; then cat /tmp/rq.log; return 1; fi
        sleep 1
        i=$((i+1))
    done
    echo "K03_HOST pid=$(cat "$XDG_RUNTIME_DIR/rq.pid")"
    # Keep the original RQHost and app payload. Only the desktop host sees the
    # supplemental executable with the shell-pack dispatch.
    (
        if [ -e /opt/k03/bin/k03-shell ]; then
            export AUTO_UI_TOOL_BIN=/opt/k03/bin/k03-shell
        fi
        own desktop "$R/bin/ui-desktop" --apps-dir "$AUTO_OS_ROOT/apps"
    ) &
}

launcher_start() {
    own launcher "$R/bin/ui-desktop" --launch-installed launcher --render-mode rq \
       --packages-root "$R/share/autoos/packages" \
       --release-manifest "$R/share/autoos/releases/launcher.release.json" &
}

session_status() {
    ps
    ls -la "$XDG_RUNTIME_DIR/autoos-rq"
    for f in /tmp/desktop.log /tmp/rq.log /tmp/launcher.log; do
        if [ -f "$f" ]; then echo "$f"; tail -20 "$f"; fi
    done
}

# Call only after closing the UI windows. Fail closed if a child is still
# alive, its status was lost, or this is not the explicitly created session.
session_finish() {
    local role pid rc root=$XDG_RUNTIME_DIR
    [ "$root" = /root/k03/run ] && [ -d "$root" ] && [ ! -L "$root" ] || return 1
    for role in launcher rq desktop; do
        pid=$(cat "$root/$role.pid") && rc=$(cat "$root/$role.rc") || return 1
        [ "$rc" = 0 ] && [ ! -d "/proc/$pid" ] || return 1
        echo "K03_GONE role=$role pid=$pid rc=$rc"
    done
    ps -o pid,ppid,args
    if ps -o args | grep -qE '^/(run/current-system/sw/|opt/k03/bin/)'; then return 1; fi
    kill -TERM "$wm" && wait "$wm" && [ ! -d "/proc/$wm" ] || return 1
    echo "K03_WESTON_EXIT pid=$wm rc=0"
    ps -o pid,ppid,args
    ls -la "$root/autoos-rq"
    # Only private, single-use files owned by this guest. Unknown entries
    # make rmdir fail so they stay available for diagnosis.
    [ ! -L "$root/autoos-rq" ] || return 1
    for f in "$root"/autoos-rq/autodesk-*.sock; do
        if [ -S "$f" ]; then rm "$f" || return 1; fi
    done
    rm -f "$root/autoos-rq/autodesk-rqhost-lock.lock" || return 1
    rmdir "$root/autoos-rq" || return 1
    for role in launcher rq desktop; do
        rm "$root/$role.pid" "$root/$role.rc" || return 1
    done
    rmdir "$root" && echo K03_RUNTIME_REMOVED
}
