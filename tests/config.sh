#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
for arch in amd64 arm64; do
    for profile in standard minimal; do
        config=$(./build.sh --release nile --arch "$arch" --profile "$profile" --print-config)
        grep -Fxq "arch=$arch" <<< "$config"
        grep -Fxq "profile=$profile" <<< "$config"
        grep -Fxq locales <<< "$config"
        [[ $(grep -c '^deb ' <<< "$config") = 3 ]]
        for suite in nile nile-security nile-updates; do
            grep -Fxq "deb [signed-by=09FFC10EA273DD29A986B1108B313CEAFF592D96] https://archive.openkylin.top/openkylin $suite main cross pty" <<< "$config"
        done
        if grep -Eq 'proposed|yangtze|openkylin-archive-anything' <<< "$config"; then exit 1; fi
        if [[ $profile == standard ]]; then grep -Fxq sudo <<< "$config"; else
            if grep -Fxq sudo <<< "$config"; then exit 1; fi
        fi
    done
done
for spec in '--arch riscv64' '--arch loong64' '--release unknown' '--profile unknown' '--profile'; do
    read -ra args <<< "$spec"
    if ./build.sh --arch amd64 --print-config "${args[@]}" >/dev/null 2>&1; then
        echo "Unexpected success: $spec" >&2; exit 1
    fi
done
