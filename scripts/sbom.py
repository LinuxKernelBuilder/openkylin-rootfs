"""Produce a CycloneDX 1.6 inventory of the DPKG packages in this exact archive."""
import hashlib
import json
from pathlib import Path
import sys
from urllib.parse import quote


def inventory(manifest, digest):
    components = []
    for line in manifest.read_text().splitlines():
        name, version, arch = line.split("\t")
        purl = f"pkg:deb/openkylin/{quote(name, safe='')}@{quote(version, safe='')}?arch={arch}"
        components.append({"type": "library", "name": name, "version": version,
                           "purl": purl, "bom-ref": purl})
    if not components or len({c["bom-ref"] for c in components}) != len(components):
        raise ValueError("Empty or duplicate package inventory")
    return {"bomFormat": "CycloneDX", "specVersion": "1.6", "version": 1,
            "metadata": {"component": {"type": "operating-system", "name": "openKylin",
                                       "version": "nile", "hashes": [{"alg": "SHA-256", "content": digest}]}},
            "components": components}


if __name__ == "__main__":
    manifest, archive = map(Path, sys.argv[1:])
    with archive.open("rb") as stream:
        hasher = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(block)
        digest = hasher.hexdigest()
    print(json.dumps(inventory(manifest, digest), indent=2))
