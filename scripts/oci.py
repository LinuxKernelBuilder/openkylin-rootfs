"""Make deterministic multi-platform OCI layouts from the exact tested tar.gz files."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys

MEDIA = "application/vnd.oci.image."


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def digest_file(stream):
    digest = hashlib.sha256()
    for block in iter(lambda: stream.read(1024 * 1024), b""):
        digest.update(block)
    return digest.hexdigest()


def make_layout(assets, layout, suffix, source, revision):
    blobs = layout / "blobs/sha256"
    blobs.mkdir(parents=True)
    (layout / "oci-layout").write_text('{"imageLayoutVersion":"1.0.0"}')

    def store(kind, obj):
        data = encode(obj)
        digest = hashlib.sha256(data).hexdigest()
        (blobs / digest).write_bytes(data)
        return {"mediaType": MEDIA + kind, "digest": "sha256:" + digest, "size": len(data)}

    images = []
    for arch in ("amd64", "arm64"):
        archive = assets / f"openkylin-rootfs-{arch}{suffix}.tar.gz"
        with archive.open("rb") as stream, gzip.open(archive) as unpacked:
            compressed, diff_id = digest_file(stream), digest_file(unpacked)
        try:
            os.link(archive, blobs / compressed)
        except OSError:
            shutil.copyfile(archive, blobs / compressed)
        layer = {"mediaType": MEDIA + "layer.v1.tar+gzip", "digest": "sha256:" + compressed,
                 "size": archive.stat().st_size}
        platform = {"os": "linux", "architecture": arch}
        config = store("config.v1+json", {**platform, "rootfs": {"type": "layers", "diff_ids": ["sha256:" + diff_id]},
                       "config": {"Cmd": ["/bin/sh"], "Labels": {"org.opencontainers.image.source": source,
                                                                 "org.opencontainers.image.revision": revision}}})
        manifest = store("manifest.v1+json", {"mediaType": MEDIA + "manifest.v1+json", "schemaVersion": 2,
                                               "config": config, "layers": [layer]})
        images.append(dict(manifest, platform=platform))
    index = store("index.v1+json", {"schemaVersion": 2, "mediaType": MEDIA + "index.v1+json", "manifests": images})
    (layout / "index.json").write_bytes(encode({"schemaVersion": 2, "manifests": [
        dict(index, annotations={"org.opencontainers.image.ref.name": "rootfs"})]}))
    return index["digest"]


if __name__ == "__main__":
    assets, layout, profile, source, revision = sys.argv[1:]
    if profile not in ("standard", "minimal"):
        raise SystemExit("invalid profile")
    print(make_layout(Path(assets), Path(layout), "-minimal" if profile == "minimal" else "", source, revision))
