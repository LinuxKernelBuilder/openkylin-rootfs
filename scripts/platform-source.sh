#!/usr/bin/env bash
set -euo pipefail
arch=${1:?architecture} dest=${2:?new output directory}
mkdir "$dest"
cd "$dest"
case "$arch" in
  amd64) expected=b4c8be9c8b8d75295cd651bf7a847cfc4c2737b894f17cb4dd549e3115832336;;
  arm64) expected=fdc473f2e79c95453b70832087882a3beb3e3fa9f00e5eeb31a91e6484d74ba2;;
  *) exit 2;;
esac
name=openkylin-rootfs-$arch-minimal.tar.gz
base=https://github.com/LinuxKernelBuilder/openkylin-rootfs/releases/download/v1.2.0
curl --retry 3 -fsSL "$base/$name" -o "$name.part"
echo "$expected  $name.part" | sha256sum -c -
mv "$name.part" "$name"
echo "$expected  $name" > SHA256SUMS
