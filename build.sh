#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"
release=nile
arch=
profile=standard
plan=false
experimental=false
usage() {
    echo 'Usage: build.sh [--release nile] [--arch amd64|arm64] [--profile standard|minimal] [--print-config]'
}
die() { echo "$*" >&2; exit 1; }
while (($#)); do
    case $1 in
        --release|--arch|--profile)
            (($# >= 2)) || die "Missing value for $1"
            case $1 in
                --release) release=$2 ;;
                --arch) arch=$2 ;;
                --profile) profile=$2 ;;
            esac
            shift 2 ;;
        --experimental) experimental=true; shift ;;
        --print-config) plan=true; shift ;;
        -h|--help) usage; exit 0 ;;
        *) usage >&2; die "Unknown argument: $1" ;;
    esac
done

arch=${arch:-$(dpkg --print-architecture)}
[[ $release == nile ]] || die "Unsupported release: $release"
case $arch in
    amd64|arm64) ;;
    riscv64|loong64) $experimental || die "Experimental architecture: $arch" ;;
    *) die "Unsupported architecture: $arch" ;;
esac
lists=(config/profiles/base.list)
case $profile in
    standard) lists+=(config/profiles/standard.list) ;;
    minimal) ;;
    *) die "Unsupported profile: $profile" ;;
esac

packages=$(awk '
    /^[[:space:]]*(#|$)/ {next}
    !/^[a-z0-9][a-z0-9+.-]+$/ || seen[$0]++ {
        print FILENAME ":" FNR ": invalid or duplicate package: " $0 > "/dev/stderr"; exit 1
    }
    {print}
' "${lists[@]}")
archive=https://archive.openkylin.top/openkylin
fingerprint=09FFC10EA273DD29A986B1108B313CEAFF592D96
sources=()
for suite in "$release" "$release-security" "$release-updates"; do
    sources+=("deb [signed-by=$fingerprint] $archive $suite main cross pty")
done
if $plan; then
    printf 'release=%s\narch=%s\nprofile=%s\n' "$release" "$arch" "$profile"
    printf '%s\n' "${sources[@]}" "$packages"
    exit
fi

[[ $(uname -s) == Linux && $EUID == 0 ]] || die 'Run on Linux as root (sudo ./build.sh).'
if [[ $(dpkg --print-architecture) != "$arch" ]]; then
    $experimental || die "Use a native $arch host."
    arch-test "$arch" || die "No working binfmt interpreter for $arch"
fi
export DEBIAN_FRONTEND=noninteractive LC_ALL=C
out="${OUT_DIR:-$PWD/rootfs}"
dest="$out/$release-$arch-$profile"
[[ ! -e $dest ]] || die "Output already exists: $dest"
mkdir -p "$out"
stage=$(mktemp -d "$out/.build-$arch-XXXXXXXX")
keydir=
cleanup() {
    rm -rf --one-file-system -- "$stage"
    if [[ -n $keydir ]]; then rm -rf -- "$keydir"; fi
}
trap cleanup EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM

stem=openkylin-rootfs-$arch
[[ $profile == standard ]] || stem+=-$profile
tarball=$stem.tar.gz
# APT's unprivileged verifier must be able to traverse this public-key directory.
keydir=$(mktemp -d /tmp/openkylin-keyring-XXXXXXXX)
scripts/fetch-keyring.sh "$keydir"
chmod 755 "$keydir"
chmod 644 "$keydir/archive.gpg"
keyring=$keydir/archive.gpg
bootstrap_sources=("${sources[@]}")
hooks=()
mirror=
if [[ ${ROOTFS_NETWORK_RETRY:-0} == 1 && -n ${EXPECTED_SOURCE_SNAPSHOT:-} ]]; then
    if mirror=$(python3 scripts/catalogue.py "$keyring" --match-plan "$release" "$arch" "$EXPECTED_SOURCE_SNAPSHOT"); then
        printf 'Network retry using matching signed indexes from %s\n' "$mirror"
        for i in "${!sources[@]}"; do bootstrap_sources[i]=${sources[i]/"$archive"/"$mirror"}; done
        printf '%s\n' "${sources[@]}" > "$keydir/sources.list"
        # mmdebstrap supplies the root directory as the hook shell's first argument.
        # shellcheck disable=SC2016
        hooks+=("--customize-hook=install -m 0644 $keydir/sources.list "'"$1/etc/apt/sources.list"')
    else
        echo 'Using primary on retry; no matching signed secondary snapshot' >&2
    fi
fi
mmdebstrap --mode=root --variant=minbase --architectures="$arch" \
    --keyring="$keyring" --include="$(paste -sd, <<< "$packages")" \
    --aptopt='APT::Update::Error-Mode "any"' --aptopt='Acquire::Retries "3"' \
    --hook-dir=/usr/share/mmdebstrap/hooks/merged-usr \
    --customize-hook=./config/hooks.chroot/second-stage \
    "${hooks[@]}" "$release" "$stage/$tarball" "${bootstrap_sources[@]}"

# Test the serialized filesystem, then record the exact installed package set.
mkdir "$stage/test-root"
tar --numeric-owner -xzf "$stage/$tarball" -C "$stage/test-root"
printf '%s\n' "${sources[@]}" | diff -B - "$stage/test-root/etc/apt/sources.list"
if [[ -n $mirror ]]; then
    printf '%s\n' "${bootstrap_sources[@]}" > "$stage/test-root/etc/apt/sources.list"
fi
# Only the discarded network-test copy uses host DNS.
install -m 0644 /etc/resolv.conf "$stage/test-root/etc/resolv.conf"
chroot "$stage/test-root" /bin/sh -eu -s -- "$arch" "$release" "$packages" < tests/smoke.sh \
    | awk -F '\t' '$1 == "installed" {print $2 "\t" $3 "\t" $4}' \
    | sort > "$stage/$stem.manifest.tsv"
rm -rf --one-file-system -- "$stage/test-root"
python3 scripts/sbom.py "$stage/$stem.manifest.tsv" "$stage/$tarball" > "$stage/$stem.cdx.json"
(cd "$stage" && sha256sum "$tarball" "$stem.manifest.tsv" "$stem.cdx.json" > "$stem.sha256")
if [[ -n $mirror ]]; then
    python3 scripts/catalogue.py "$keyring" --match-plan "$release" "$arch" "$EXPECTED_SOURCE_SNAPSHOT" --used-mirror "$mirror" > /dev/null
fi
chmod 755 "$stage"
mv -T -- "$stage" "$dest"
printf 'Built %s\n' "$dest"
