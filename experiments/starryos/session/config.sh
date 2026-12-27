#!/bin/sh
# V-05. The private root and both service logs remain in this disposable guest.
set -eu
umask 077
unset USERPROFILE AUTOOS_UI_STATE_PATH AUTOOS_DAEMON
HOME=$(mktemp -d /tmp/k03-config.XXXXXX)
export HOME
cd "$HOME"
export XDG_RUNTIME_DIR="$HOME/run" XDG_CONFIG_HOME="$HOME/.config"
export XDG_DATA_HOME="$HOME/data" XDG_CACHE_HOME="$HOME/cache"
export AUTOOS_CONFIG_ROOT="$XDG_CONFIG_HOME/autoos" AUTOOS_BACK_PORT=17701
mkdir -p "$XDG_RUNTIME_DIR" "$AUTOOS_CONFIG_ROOT" "$XDG_DATA_HOME" "$XDG_CACHE_HOME"
echo "K03_CONFIG begin uid=$(id -u) root=$AUTOOS_CONFIG_ROOT"
exec /opt/k03/config_http
