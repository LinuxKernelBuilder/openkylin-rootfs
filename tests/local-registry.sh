#!/usr/bin/env bash
# Start an ephemeral registry on this runner's loopback interface.
set -euo pipefail
sudo apt-get update -o APT::Update::Error-Mode=any
sudo apt-get install -y --no-install-recommends docker-registry skopeo
mkdir -p "$RUNNER_TEMP/registry-data"
cat > "$RUNNER_TEMP/registry.yml" <<EOF
version: 0.1
storage:
  filesystem:
    rootdirectory: $RUNNER_TEMP/registry-data
http:
  addr: 127.0.0.1:5053
EOF
sudo mkdir -p /etc/containers/registries.conf.d
printf '[[registry]]\nlocation="127.0.0.1:5053"\ninsecure=true\n' | sudo tee /etc/containers/registries.conf.d/ci-local.conf > /dev/null
docker-registry serve "$RUNNER_TEMP/registry.yml" > "$RUNNER_TEMP/registry.log" 2>&1 &
curl -fsS --retry 8 --retry-connrefused http://127.0.0.1:5053/v2/
