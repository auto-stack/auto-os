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
    [ ! -e "$R" ] || return 1
    mkdir -p /run/current-system "$XDG_CONFIG_HOME" "$XDG_DATA_HOME" "$AUTO_OS_ROOT/apps" "$XDG_RUNTIME_DIR" || return 1
    chmod 700 "$XDG_RUNTIME_DIR" || return 1
    cp -R /opt/k03/sw "$R" || return 1
    (cd "$R" && sha256sum -c /opt/k03/SHA256SUMS) || return 1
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

desktop_start() {
    gnu "$AUTO_UI_TOOL_BIN" rqhost >/tmp/rq.log 2>&1 &
    rq=$!
    local i=0
    until [ -S "$XDG_RUNTIME_DIR/autoos-rq/autodesk-rqhost.sock" ]; do
        if ! kill -0 "$rq" || [ "$i" -ge 5 ]; then cat /tmp/rq.log; return 1; fi
        sleep 1
        i=$((i+1))
    done
    echo "K03_HOST pid=$rq"
    gnu "$R/bin/ui-desktop" --apps-dir "$AUTO_OS_ROOT/apps" >/tmp/desktop.log 2>&1 &
    desktop=$!
    echo "K03_DESKTOP pid=$desktop"
}

launcher_start() {
    gnu "$R/bin/ui-desktop" --launch-installed launcher --render-mode rq \
       --packages-root "$R/share/autoos/packages" \
       --release-manifest "$R/share/autoos/releases/launcher.release.json" >/tmp/launcher.log 2>&1 &
    launcher=$!
    echo "K03_LAUNCHER pid=$launcher"
}

session_status() {
    ps
    ls -la "$XDG_RUNTIME_DIR/autoos-rq"
    for f in /tmp/desktop.log /tmp/rq.log /tmp/launcher.log; do
        if [ -f "$f" ]; then echo "$f"; tail -20 "$f"; fi
    done
}
