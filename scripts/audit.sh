#!/usr/bin/env bash
set -euo pipefail
dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT
url=https://github.com/rhysd/actionlint/releases/download/v1.7.12/actionlint_1.7.12_linux_amd64.tar.gz
curl -fsSL --retry 2 "$url" -o "$dir/actionlint.tgz"
(cd "$dir" && echo '8aca8db96f1b94770f1b0d72b6dddcb1ebb8123cb3712530b08cc387b349a3d8  actionlint.tgz' | sha256sum -c - && tar -xzf actionlint.tgz actionlint)
"$dir/actionlint"
python3 - <<'PY'
from pathlib import Path
import re
for workflow in Path(".github/workflows").glob("*.yml"):
    for uses in re.findall(r"^\s*(?:-\s*)?uses:\s+(\S+)", workflow.read_text(), re.M):
        if not uses.startswith("./") and not re.fullmatch(r"[^@]+@[0-9a-f]{40}",uses):
            raise SystemExit(f"{workflow}: unpinned action {uses}")
PY
