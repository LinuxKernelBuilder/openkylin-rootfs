#!/bin/sh
# The public archive key is extracted from the official, checksum-pinned Nile keyring package.
set -eu
cp "$(dirname "$0")/../config/keys/archive.gpg" "$1/archive.gpg"
(cd "$1" && printf '%s  %s\n' 5743a461eaad03a40caddfb115d8dc77663e6565c2161c470dc5a94ea98df1f2 archive.gpg | sha256sum -c -)
