#!/usr/bin/env bash
set -euo pipefail
root=$1
arch=$2
release=$3
packages=$4
# The manifest alone goes to stdout. Test the guest binaries via chroot.
chroot "$root" /bin/sh -eu -s -- "$arch" "$release" "$packages" <<'CHROOT' | awk -F '\t' '$1 == "installed" {print $2 "\t" $3 "\t" $4}' | LC_ALL=C sort
test "$(dpkg --print-architecture)" = "$1"
. /etc/os-release
test "$ID" = openkylin
test "$VERSION_CODENAME" = "$2"
test -s /usr/share/keyrings/openkylin-archive-keyring.gpg
for extra in /etc/apt/sources.list.d/*.list /etc/apt/sources.list.d/*.sources; do
    test ! -e "$extra"
done
for locale in en_US.utf8 zh_CN.utf8; do
    locale -a | grep -Fx "$locale" >&2
done
for pkg in $3; do
    test "$(dpkg-query -W -f='${db:Status-Status}' "$pkg")" = installed
done
audit=$(dpkg --audit)
test -z "$audit" || { echo "$audit" >&2; exit 1; }
apt-get check >&2
dpkg-query -W -f='${db:Status-Status}\t${Package}\t${Version}\t${Architecture}\n'
CHROOT
