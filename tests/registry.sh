#!/usr/bin/env bash
# A fresh credentials file ensures the registry is readable by an anonymous client.
set -euo pipefail
auth=$(mktemp)
trap 'rm -f -- "$auth"' EXIT
printf '{"auths":{}}\n' > "$auth"
arch=$(dpkg --print-architecture)
for profile in standard minimal; do
    tag=$GITHUB_REF_NAME
    expected=$STANDARD_DIGEST
    if [[ $profile == minimal ]]; then tag+=-minimal; expected=$MINIMAL_DIGEST; fi
    actual=$(skopeo inspect --authfile "$auth" --raw "docker://$REGISTRY_REPO:$tag" | sha256sum | cut -d' ' -f1)
    [[ "sha256:$actual" == "$expected" ]]
    skopeo copy --authfile "$auth" --override-arch "$arch" "docker://$REGISTRY_REPO@$expected" "docker-daemon:rootfs-public:$profile"
    # shellcheck disable=SC2016
    docker run --rm --network none -e "EXPECTED_ARCH=$arch" "rootfs-public:$profile" sh -ec '
        . /etc/os-release
        test "$ID" = openkylin && test "$VERSION_CODENAME" = nile && test "$(dpkg --print-architecture)" = "$EXPECTED_ARCH"
    '
done
