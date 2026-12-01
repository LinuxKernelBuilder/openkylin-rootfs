#!/usr/bin/env bash
# Run in the checked asset directory. REGISTRY_REPO also supports a local CI registry.
set -euo pipefail
root=$(cd "$(dirname "$0")" && pwd)
registry=${REGISTRY_REPO:-ghcr.io/${GITHUB_REPOSITORY,,}}
temp=$(mktemp -d)
trap 'rm -rf -- "$temp"' EXIT
for profile in standard minimal; do
    tag=$GITHUB_REF_NAME
    if [[ $profile == minimal ]]; then tag+=-minimal; fi
    dest=docker://$registry:$tag
    expected=$(python3 "$root/oci.py" . "$temp/$profile" "$profile" "https://github.com/$GITHUB_REPOSITORY" "$GITHUB_SHA")
    if skopeo inspect --raw "$dest" > "$temp/manifest" 2> "$temp/error"; then
        actual=sha256:$(sha256sum "$temp/manifest" | cut -d' ' -f1)
        [[ "$actual" == "$expected" ]] || { echo "Existing $tag has a different digest" >&2; exit 1; }
    elif grep -Eiq 'manifest unknown|name unknown|manifest_unknown|name_unknown' "$temp/error"; then
        skopeo copy --all --preserve-digests "oci:$temp/$profile:rootfs" "$dest"
    else
        cat "$temp/error" >&2
        exit 1
    fi
    skopeo inspect --raw "$dest" > "$temp/manifest"
    echo "${expected#sha256:}  $temp/manifest" | sha256sum -c -
    jq -e '[.manifests[].platform | [.os,.architecture]] | sort == [["linux","amd64"],["linux","arm64"]]' "$temp/manifest"
    echo "$profile=$expected" >> "$GITHUB_OUTPUT"
    echo "- $registry:$tag \`$expected\`" >> "$GITHUB_STEP_SUMMARY"
done
