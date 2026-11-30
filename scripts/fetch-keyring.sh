#!/bin/sh
# Extract data only. Never install the downloaded package on the host.
set -eu
dir=$1
package=openkylin-keyring_2022.05.12-ok1_all.deb
base=https://archive.openkylin.top/openkylin/pool/_new/main/o/openkylin-keyring
curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' \
    --retry 3 --max-time 90 "$base/$package" -o "$dir/$package"
(cd "$dir" && printf '%s  %s\n' 20e08c2f2c713ff9edaf26522b0538debdce9ad4aff3b41444ba58426dab7f6c "$package" | sha256sum -c -)
dpkg-deb -x "$dir/$package" "$dir/extracted"
cp "$dir/extracted/usr/share/keyrings/openkylin-archive-keyring.gpg" "$dir/archive.gpg"
(cd "$dir" && printf '%s  %s\n' 5743a461eaad03a40caddfb115d8dc77663e6565c2161c470dc5a94ea98df1f2 archive.gpg | sha256sum -c -)
