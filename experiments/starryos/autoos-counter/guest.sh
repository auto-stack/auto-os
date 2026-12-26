#!/bin/sh
# Run in the Alpine guest. Only the Auto clients use the GNU runtime.
set -eu
T=/opt/autoos-tests
R=/opt/autoos
id=$(cat "$T/run-id")
echo "OS125_BEGIN run=$id"
uname -a
trap 'echo OS125_GUEST_FAILED' EXIT
cd "$R"
sha256sum -c "$T/SHA256SUMS"
sha256sum hello-ac.elf
sh "$T/native.sh" "$R/hello-ac.elf"
cd /
# Collect the independent-window result even if a separate IPC check fails.
failed=0
"$T/ipc" || failed=1
export HOME=/root
export XDG_RUNTIME_DIR=$(mktemp -d /root/os125.XXXXXX)
chmod 700 "$XDG_RUNTIME_DIR"
export WAYLAND_DISPLAY=wayland-0
export AUTO_OS_RQHOST_LAUNCHER="$R/libexec/autoos/tools-checked-av/bin/auto-ui-tool"
unset DISPLAY
( . /opt/autoos-gnu/env.sh; sh "$T/verify.sh" ) || failed=1
apkdir=/usr/local/wayland-apks
apk verify --no-network "$apkdir"/*/*/APKINDEX.tar.gz "$apkdir"/*/*/*.apk > /tmp/verified
apk add --no-progress --no-network --repositories-file "$apkdir/repositories" \
    weston weston-backend-drm weston-shell-desktop weston-clients wayland-utils
LIBSEAT_BACKEND=noop weston --backend=drm-backend.so --renderer=pixman \
    --socket="$WAYLAND_DISPLAY" --no-config --idle-time=0 --log=/tmp/weston.log &
wm=$!
i=0
while [ ! -S "$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY" ]; do
    if ! kill -0 "$wm" || [ "$i" -ge 45 ]; then cat /tmp/weston.log; exit 1; fi
    sleep 1
    i=$((i + 1))
done
cat /tmp/weston.log
echo "OS125_WESTON pid=$wm runtime=$XDG_RUNTIME_DIR socket=$WAYLAND_DISPLAY"
ls -ld "$XDG_RUNTIME_DIR"
export PATH="$T/bin:$PATH"
fc-match -f 'OS125_TITLE_FONT file=%{file}\n' sans-serif

# Confirm PID disappearance after the owning process has collected status.
gone() {
    n=0
    while kill -0 "$1" 2>/dev/null; do
        if [ "$n" -ge 5 ]; then
            echo "OS125_BUSY pid=$1"
            cat "/proc/$1/status" || true
            return 1
        fi
        sleep 1
        n=$((n + 1))
    done
    echo "OS125_REAPED pid=$1 waits=$n"
}

launch() {
    mode=$1
    phase=$2
    log=/tmp/$mode-$phase.log
    echo "OS125_OPEN mode=$mode phase=$phase"
    (
        . /opt/autoos-gnu/env.sh
        set -- "$R/bin/ui-desktop" --launch-installed counter --render-mode "$mode" \
          --packages-root "$R/share/autoos/packages" \
          --release-manifest "$R/share/autoos/releases/counter.release.json"
        if [ "$mode" = rq ] && [ "$phase" != interrupt ]; then
            exec "$T/supervise" "$@"
        fi
        exec "$@"
    ) >"$log" 2>&1 &
    owner=$!
    i=0
    until grep -q 'child_pid=' "$log"; do
        if ! kill -0 "$owner" || [ "$i" -ge 40 ]; then cat "$log"; return 1; fi
        sleep 1
        i=$((i + 1))
    done
    launcher=$(sed -n 's/.*spawned launcher_pid=\([0-9]*\) .*/\1/p' "$log")
    child=$(sed -n 's/.*child_pid=\([0-9]*\) .*/\1/p' "$log")
    auto=$(sed -n 's/.*rqhost session host absent.* pid=\([0-9]*\) .*/\1/p' "$log")
    cat "$log"
    sleep 1
    ls -la "$XDG_RUNTIME_DIR"
    if [ "$mode" = rq ]; then
        endpoint="$XDG_RUNTIME_DIR/autoos-rq/autodesk-rqhost.sock"
        ls -la "$XDG_RUNTIME_DIR/autoos-rq"
        if [ -S "$endpoint" ]; then
            echo "OS125_SOCKET host=${auto:-$host} child=$child path=$endpoint"
        else
            echo "OS125_MISSING_SOCKET $endpoint"
            failed=1
        fi
        ls -l "/proc/${auto:-$host}/fd" "/proc/$child/fd" | grep -E 'socket|autoos-rq' || true
    fi
    ps
    if [ "$phase" = first ]; then
        grep -E 'autoos-gnu|libwayland|ld-linux' "/proc/$child/maps" || true
    fi
    echo "OS125_READY mode=$mode phase=$phase launcher=$launcher child=$child auto=$auto"
    if [ "$phase" = interrupt ]; then
        [ -z "$auto" ] || return 1
        sleep 5
        cat /tmp/host.log
        grep -Fq '[rqhost] first frame `counter`' /tmp/host.log || failed=1
        echo "OS125_SIGTERM pid=$host child=$child"
        kill -TERM "$host" || return 1
        host_rc=0
        wait "$host" || host_rc=$?
        echo "OS125_HOST_EXIT rc=$host_rc"
        [ "$host_rc" = 143 ] || failed=1
    fi
    rc=0
    wait "$owner" || rc=$?
    cat "$log"
    echo "OS125_EXIT mode=$mode phase=$phase rc=$rc"
    sleep 1
    ps
    [ "$rc" = 0 ] || return 1
    gone "$child" || return 1
    if [ "$mode" = independent ]; then
        [ -z "$auto" ] || return 1
    elif [ "$phase" = interrupt ]; then
        grep -q 'exit=HostLost' "$log" || return 1
        gone "$host" || return 1
    else
        [ -n "$auto" ] || return 1
        grep -Fxq "OS125_WAIT role=adopted pid=$auto rc=0" "$log" || return 1
        grep -Fxq "OS125_WAIT role=launcher pid=$launcher rc=0" "$log" || return 1
        gone "$auto" || return 1
    fi
    echo "OS125_CLOSED mode=$mode phase=$phase"
}

for m in independent rq; do
    if launch "$m" first; then
        launch "$m" reopen || failed=1
    else
        failed=1
    fi
done
( . /opt/autoos-gnu/env.sh; exec "$AUTO_OS_RQHOST_LAUNCHER" rqhost ) >/tmp/host.log 2>&1 &
host=$!
echo "OS125_EXPLICIT pid=$host"
sleep 2
launch rq interrupt || failed=1
cat /tmp/host.log
kill "$wm"
wait "$wm" || true
[ "$failed" = 0 ]
echo "OS125_END run=$id"
trap - EXIT
echo OS125_GUEST_DONE
