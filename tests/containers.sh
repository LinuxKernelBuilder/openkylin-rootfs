#!/usr/bin/env bash
set -euo pipefail
cd "$1"
arch=$2
shopt -s nullglob
images=(*.tar.gz)
[[ ${#images[@]} == 1 ]]
sha256sum -c ./*.sha256
for engine in docker podman; do
    cmd=("$engine")
    if [[ $engine == podman ]]; then cmd=(sudo podman); fi
    "${cmd[@]}" import "${images[0]}" localhost/openkylin:smoke
    # Variables in the quoted script belong to the guest.
    # shellcheck disable=SC2016
    "${cmd[@]}" run --rm --network none -e "EXPECTED_ARCH=$arch" localhost/openkylin:smoke /bin/sh -ec '
        . /etc/os-release
        test "$ID" = openkylin && test "$(dpkg --print-architecture)" = "$EXPECTED_ARCH" || exit 1
        getconf LONG_BIT
        /bin/uname -r
    '
done
printf '%s packages, %s archive bytes, host kernel %s\n' \
    "$(wc -l < "$(basename "${images[0]}" .tar.gz).manifest.tsv")" \
    "$(stat -c %s "${images[0]}")" "$(uname -r)" >> "$GITHUB_STEP_SUMMARY"
python3 - <<'PY'
import os, statistics, subprocess, time
samples=[]
for _ in range(3):
    start=time.monotonic()
    subprocess.run(["docker","run","--rm","--network","none","localhost/openkylin:smoke","/bin/true"],check=True)
    samples.append(time.monotonic()-start)
with open(os.environ["GITHUB_STEP_SUMMARY"],"a") as report:
    print(f"Docker start/run/remove, 3 warm runs: median {statistics.median(samples):.3f}s; host {os.uname().machine}",file=report)
PY
