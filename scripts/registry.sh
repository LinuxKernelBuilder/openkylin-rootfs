#!/usr/bin/env bash
# Run in the verified release assets directory with Docker already logged in.
set -euo pipefail
repo="ghcr.io/${GITHUB_REPOSITORY,,}"
version=${GITHUB_REF_NAME:?}
for profile in standard minimal; do
    refs=()
    suffix=
    if [[ $profile == minimal ]]; then suffix=-minimal; fi
    for arch in amd64 arm64; do
        ref="$repo:$version-$arch-$profile"
        docker import --platform "linux/$arch" --change 'CMD ["/bin/sh"]' \
            --change "LABEL org.opencontainers.image.source=https://github.com/$GITHUB_REPOSITORY" \
            --change "LABEL org.opencontainers.image.revision=$GITHUB_SHA" \
            "openkylin-rootfs-$arch$suffix.tar.gz" "$ref"
        docker push "$ref"
        refs+=("$(docker inspect --format '{{index .RepoDigests 0}}' "$ref")")
    done
    docker buildx imagetools create --tag "$repo:$version$suffix" "${refs[@]}"
    docker buildx imagetools inspect --raw "$repo:$version$suffix" |
        jq -e '[.manifests[].platform | select(.os=="linux") | .architecture] | sort == ["amd64","arm64"]'
done
