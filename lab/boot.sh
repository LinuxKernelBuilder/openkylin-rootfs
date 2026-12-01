#!/usr/bin/env bash
# Boot the archive as an initramfs with an actual Ubuntu kernel under QEMU/TCG.
set -euo pipefail
archive=$(realpath "$1")
work=$(mktemp -d)
trap 'sudo rm -rf --one-file-system -- "$work"' EXIT
cd "$work"
# Resolve the signed Ubuntu generic image package without installing a host kernel.
package=$(apt-cache depends linux-image-generic | awk '/Depends: linux-image-[0-9].*-generic$/ {print $2; exit}')
test -n "$package"
apt-get download "$package"
dpkg-deb -x ./*.deb kernel
image=$(find kernel/boot -name 'vmlinuz-*' -print -quit)
test -s "$image"
mkdir root
sudo tar --numeric-owner -xzf "$archive" -C root
sudo tee root/init > /dev/null <<'GUEST'
#!/bin/sh
set -eu
mount -t proc proc /proc
mount -t sysfs sysfs /sys
. /etc/os-release
test "$ID" = openkylin
arch=$(dpkg --print-architecture)
test -z "$(dpkg --audit)"
echo "OPENKYLIN_BOOT_OK $arch $(uname -r)"
echo o > /proc/sysrq-trigger
GUEST
sudo chmod +x root/init
(cd root && sudo find . -print0 | sudo cpio --null --quiet -o -H newc | gzip -1) > initrd.gz
arch=$(dpkg --print-architecture)
case "$arch" in
    amd64) qemu=(qemu-system-x86_64 -machine pc); console=ttyS0 ;;
    arm64) qemu=(qemu-system-aarch64 -machine virt -cpu cortex-a72); console=ttyAMA0 ;;
    *) exit 1 ;;
esac
timeout 240 "${qemu[@]}" -accel tcg -m 2048 -smp 2 -display none -nic none -no-reboot -serial stdio \
    -kernel "$image" -initrd initrd.gz -append "console=$console panic=-1 rdinit=/init" > boot.log 2>&1 || {
        tail -80 boot.log; exit 1
    }
grep -E "^OPENKYLIN_BOOT_OK $arch " boot.log | tee -a "$GITHUB_STEP_SUMMARY"
