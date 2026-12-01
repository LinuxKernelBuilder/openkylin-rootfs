#!/usr/bin/env bash
set -euo pipefail
sample=$1
evidence="evidence-$sample"
mkdir "$evidence"
epoch=$(python3 scripts/plan.py --profile minimal --source-epoch)
export SOURCE_DATE_EPOCH=$epoch
key=$(mktemp -d)
scripts/fetch-keyring.sh "$key"
args=(--release nile --arch amd64 --profile minimal --keyring "$key/archive.gpg")
python3 scripts/plan.py "${args[@]}" --matrix-file before.json
snapshot=$(jq -er '.include[0].source_snapshot' before.json)
python3 scripts/ci-stage.py --retry-network build sudo --preserve-env=ROOTFS_NETWORK_RETRY env \
    SOURCE_DATE_EPOCH="$epoch" EXPECTED_SOURCE_SNAPSHOT="$snapshot" ./build.sh --arch amd64 --profile minimal
python3 scripts/plan.py "${args[@]}" --matrix-file after.json
cmp before.json after.json
cp before.json "$evidence/inputs.json"
stem=rootfs/nile-amd64-minimal/openkylin-rootfs-amd64-minimal
cp "$stem.manifest.tsv" "$evidence/packages.tsv"
sha256sum "$stem.tar.gz" | cut -d' ' -f1 > "$evidence/archive.sha256"
dpkg-query -W mmdebstrap apt dpkg gzip tar > "$evidence/tools.tsv"
python3 - "$stem.tar.gz" > "$evidence/members.tsv" <<'PY'
import hashlib,sys,tarfile
with tarfile.open(sys.argv[1], 'r|gz') as archive:
    for m in archive:
        data=hashlib.sha256()
        if m.isfile():
            with archive.extractfile(m) as stream:
                for block in iter(lambda: stream.read(1048576),b''):
                    data.update(block)
        print(m.name,m.mode,m.uid,m.gid,m.mtime,m.type,m.linkname,data.hexdigest(),sep='\t')
PY
