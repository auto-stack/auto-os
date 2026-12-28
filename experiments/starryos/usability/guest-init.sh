#!/bin/sh
# OpenRC starry-autorun invokes /test_runner.sh once per boot.
set -eu
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
system=/run/k03b
runtime=/run/user/1000
sw=/run/current-system/sw
apkdir=/usr/local/wayland-apks
wm=

# The directory lives on tmpfs. Keep both the boot latch and diagnostics
# through shutdown, even if preparation failed partway through.
[ "$(id -u)" = 0 ] || exit 1
umask 077
if ! mkdir "$system"; then
    echo K03B_REFUSED_ALREADY_STARTED
    exit 1
fi

finish() {
    result=$?
    trap - EXIT HUP INT TERM
    set +e
    if [ -n "$wm" ]; then
        kill -TERM "$wm" || result=1
        wait "$wm"
        status=$?
        echo "K03B_WAIT role=weston pid=$wm rc=$status"
        [ "$status" = 0 ] && [ ! -d "/proc/$wm" ] || result=1
    fi
    if [ "$result" != 0 ]; then
        echo "K03B_FAIL stage=$stage"
        tail -20 "$system"/weston.* 2>/dev/null
    fi
    sync || result=1
    echo "K03B_CLOSED rc=$result"
    exit "$result"
}
stage=identity
trap finish EXIT
trap 'exit 1' HUP INT TERM
echo "K03B_INIT pid=$$"
if ! id auto >/dev/null 2>&1; then
    addgroup -g 1000 auto
    adduser -D -H -G auto -u 1000 -s /bin/sh auto
fi
[ "$(id -u auto)" = 1000 ] && [ "$(id -g auto)" = 1000 ] || exit 1
if [ ! -e /home/auto ]; then
    mkdir /home/auto
    chown 1000:1000 /home/auto
fi
[ ! -L /home/auto ] && [ -d /home/auto ] || exit 1
[ "$(stat -c %u:%g:%a /home/auto)" = 1000:1000:700 ]
mkdir -p /run/user
chmod 755 /run/user
mkdir "$runtime"
chown 1000:1000 "$runtime"
stage=payload
umask 022
(cd / && sha256sum -c /opt/k03b/overlay.sha256) >"$system/overlay.log"
mkdir /run/current-system
cp -R /opt/k03/sw "$sw"
(cd "$sw" && sha256sum -c /opt/k03/SHA256SUMS) >"$system/payload.log"
if [ -f /opt/k03/shell.sha256 ]; then
    (cd /opt/k03 && sha256sum -c shell.sha256)
    echo K03B_INSTALLED source=legacy
else
    [ -x /opt/k03b/k03b-desktop ] && [ ! -e /opt/k03/bin/k03-shell ] || exit 1
    echo K03B_INSTALLED source=bundle
fi
stage=apk
apk verify --no-network "$apkdir"/*/*/APKINDEX.tar.gz "$apkdir"/*/*/*.apk >"$system/apk.log"
apk add --no-progress --no-network --repositories-file "$apkdir/repositories" \
    weston weston-backend-drm weston-shell-desktop weston-clients wayland-utils

# Weston owns the DRM seat. Only its socket is handed to the auto user.
stage=weston
umask 077
XDG_RUNTIME_DIR="$system" LIBSEAT_BACKEND=noop weston --backend=drm-backend.so \
    --renderer=pixman --socket=wayland-0 --no-config --idle-time=0 \
    --log="$system/weston.log" >"$system/weston.err" 2>&1 &
wm=$!
i=0
until [ -S "$system/wayland-0" ]; do
    kill -0 "$wm"
    [ "$i" -lt 45 ]
    sleep 1
    i=$((i+1))
done
chown 1000:1000 "$system/wayland-0"
chmod 600 "$system/wayland-0"
chmod 711 "$system"
echo "K03B_WESTON pid=$wm socket=$system/wayland-0"

# A login shell here would re-source the Starry root console profile.
stage=session
cd /
su -s /bin/sh auto -c 'exec /bin/sh /opt/k03b/user-session.sh'
