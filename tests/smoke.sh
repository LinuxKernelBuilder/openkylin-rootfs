#!/bin/sh
set -eu
test "$(dpkg --print-architecture)" = "$1"
# Supplied by base-files in the guest.
# shellcheck source=/dev/null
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
apt-get update --error-on=any >&2
apt-get check >&2
dpkg-query -W -f='${db:Status-Status}\t${Package}\t${Version}\t${Architecture}\n'
# Exercise package transactions only after exporting the original image inventory.
apt-get -s upgrade >&2
apt-get install -y --no-install-recommends tree >&2
tree --version >&2
apt-get purge -y tree >&2
apt-get check >&2
