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
case "$1" in
    amd64|arm64)
        # Seed a real older package from the same signed indexes in this discarded copy.
        seeded=
        for pkg in libao-common libkf5guiaddons-data unixodbc-common; do
            if dpkg-query -W -f='${db:Status-Status}' "$pkg" 2>/dev/null | grep -qx installed; then continue; fi
            candidate=$(apt-cache policy "$pkg" | awk '/Candidate:/ {print $2}')
            for old in $(apt-cache madison "$pkg" | awk '{print $3}'); do
                if dpkg --compare-versions "$old" lt "$candidate"; then
                    apt-get install -y --no-install-recommends "$pkg=$old" >&2
                    test "$(dpkg-query -W -f='${Version}' "$pkg")" = "$old"
                    seeded=$pkg
                    break 2
                fi
            done
        done
        test -n "$seeded" || { echo 'No signed two-version upgrade fixture available' >&2; exit 1; }
        apt-get -y upgrade >&2
        test "$(dpkg-query -W -f='${Version}' "$seeded")" = "$candidate"
        echo "Verified APT upgrade: $seeded $old -> $candidate" >&2
        apt-get purge -y "$seeded" >&2 ;;
    *) apt-get -y upgrade >&2 ;;
esac
audit=$(dpkg --audit)
test -z "$audit"
apt-get install -y --no-install-recommends tree >&2
tree --version >&2
apt-get purge -y tree >&2
apt-get check >&2
