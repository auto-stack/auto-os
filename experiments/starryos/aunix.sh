set -eo pipefail
exec > >(sudo -n tee /dev/ttyS0) 2>&1
export R=/mnt/payload
export AUTO_OS_RQHOST_LAUNCHER=$R/libexec/autoos/tools-checked-av/bin/auto-ui-tool
export NIX_LD_LIBRARY_PATH=/mnt/lib:$NIX_LD_LIBRARY_PATH
export ICED_BACKEND=tiny-skia
unset DISPLAY
echo "OS125_AUNIX case=$1 t=$(date +%s.%N) boot=$(cat /proc/sys/kernel/random/boot_id) uid=$(id -u) XDG=$XDG_RUNTIME_DIR WAYLAND=$WAYLAND_DISPLAY"
show() {
    date +%s.%N
    ps -e -o pid,ppid,stat,comm,args | grep -E '[a]utonix-counter|[a]uto-ui-tool|[u]i-desktop|[c]osmic-comp' | head -8
    ss -xp |grep -E 'autonix-counter|auto-ui-tool|ui-desktop' | head -12 || :
    for f in $(pgrep -x 'auto-ui-tool|autonix-counter' || :); do
        echo "mapped $f $(readlink /proc/$f/exe)"
        awk '/libwayland-client|libxkbcommon|libc.so.6|libssl.so|libfontconfig/ {print $NF}' /proc/$f/maps | sort -u
    done
}
if [ "$1" = n ]; then
    uname -a; hostname; id; cat /etc/os-release
    findmnt /mnt; readlink -f /run/current-system; echo "$NIX_LD_LIBRARY_PATH"; ls -l /lib64/ld-linux-x86-64.so.2
    cd "$R"; sha256sum -c /mnt/SHA256SUMS
    sh /mnt/native.sh "$R/hello-ac.elf"
    /mnt/ipc
    sh /mnt/verify.sh
    echo OS125_AUNIX_PREP_PASS
    exit
fi
if [ "$1" = s ]; then show; exit; fi
case "$1" in
    i) mode=independent ;;
    r) mode=rq ;;
    h) mode=rq
       "$AUTO_OS_RQHOST_LAUNCHER" rqhost &
       hp=$!
       echo "OS125_AUNIX explicit_host=$hp"
       sleep .6 ;;
    *) exit 2 ;;
esac
"$R/bin/ui-desktop" --launch-installed counter --render-mode "$mode" \
    --packages-root "$R/share/autoos/packages" --release-manifest "$R/share/autoos/releases/counter.release.json" &
lp=$!
echo "OS125_AUNIX mode=$mode launcher=$lp"
sleep 1
show || :
if [ "$1" = h ]; then
   sleep 4
   show || :
   if kill -0 "$hp" && kill -0 "$lp"; then echo "OS125_AUNIX stop_host=$hp"; kill -TERM "$hp"; fi
   wait "$hp" || echo "OS125_AUNIX host_return=$?"
fi
rc=0
wait "$lp" || rc=$?
echo "OS125_AUNIX exit=$rc mode=$mode"
sleep .4
show || :
echo "OS125_AUNIX end=$1 $(date +%s.%N)"
exit "$rc"
