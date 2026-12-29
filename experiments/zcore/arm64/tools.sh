#!/usr/bin/env bash
# PLAN-153, Ubuntu noble arm64. No package installation or maintainer scripts.
set -euo pipefail
umask 077
export LC_ALL=C
lock="$(realpath -e "$(dirname "$0")/tools.sha512")"
p="${ARM64_GUEST_SCOPE:-$HOME/autostack/plan-artifacts/plan-153/auto-os}"
[[ "$p" == "$HOME/autostack/plan-artifacts/plan-153/auto-os" ]]
[[ "$(realpath -e "$p")" == "$p" && -O $p && -d $p && $(stat -c %a "$p") == 700 ]]
[[ $(dpkg --print-architecture) == arm64 ]]
cd "$p"
case "${1:-fetch}" in
  fetch)
    mkdir debs
    cd debs
    # Save the InRelease and literal Packages bytes used in this run.
    for suite in noble noble-updates; do
      stem="mirrors.tuna.tsinghua.edu.cn_ubuntu-ports_dists_$suite"
      cp "/var/lib/apt/lists/${stem}_InRelease" .
      for component in main universe; do
        idx="${component}_binary-arm64_Packages"
        /usr/lib/apt/apt-helper cat-file "/var/lib/apt/lists/${stem}_$idx"* >"${suite}_$idx"
      done
    done
    mapfile -t packages < <(awk -F_ '{split($1,n," "); gsub(/%3a/,":",$2); print n[2]"="$2}' "$lock")
    apt-get --print-uris download "${packages[@]}" >uris
    apt-get download "${packages[@]}" 2>&1 | tee download.log
    ;;
  unpack|verify)
    # Reproduce from a saved debs/ even if the mirror has rotated versions.
    [[ -d debs && ! -L debs && -O debs ]]
    cd debs
    ;;
  *) echo 'usage: tools.sh [fetch|unpack|verify]' >&2; exit 2 ;;
esac

# Bind each deb to both the checked-in pins and Ubuntu-signed indices.
indices=()
for suite in noble noble-updates; do
  release="mirrors.tuna.tsinghua.edu.cn_ubuntu-ports_dists_${suite}_InRelease"
  gpgv --keyring /usr/share/keyrings/ubuntu-archive-keyring.gpg "$release"
  grep -Fx "Suite: $suite" "$release"
  grep '^Date: ' "$release"
  for component in main universe; do
    idx="${suite}_${component}_binary-arm64_Packages"
    awk -v c="$component/binary-arm64/Packages" -v p="$idx" \
        'length($1)==64 && $3==c {print $1 "  " p}' "$release" | sha256sum -c -
    indices+=("$idx")
  done
done
awk 'NR==FNR {want[$1]=$2; next} $1=="SHA512:" {delete want[$2]}
     END {for (h in want) print "Unsigned:",want[h]; exit(length(want)>0)}' "$lock" "${indices[@]}"
sha512sum --strict -c "$lock"
if [[ ${1:-fetch} != verify ]]; then
  t="$p/tools"
  mkdir "$t"
  while read -r digest file; do
    dpkg-deb -x "$file" "$t"
  done <"$lock"
  chmod 700 "$t"
  # Ubuntu's GCC wrapper and specs have absolute /usr paths. Relocate only
  # the private copies. Use -static so the guest needs no musl interpreter.
  for file in usr/bin/aarch64-linux-musl-gcc usr/lib/aarch64-linux-musl/musl-gcc.specs; do
    cp -p "$t/$file" "$(basename "$file").upstream"
    sed -i "s|/usr/|$t/usr/|g" "$t/$file"
  done
fi
