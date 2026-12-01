#!/bin/sh
set -eu
printf '%s\n' "${ImageVersion:-local}"
dpkg-query -W -f='${Package}\t${Version}\n' mmdebstrap apt dpkg tar gzip gpgv python3 coreutils
