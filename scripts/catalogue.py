"""Observe signed mirrors, advertised suites and candidate package dependencies."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from email.parser import Parser

from plan import index_hashes, signed_index, snapshot_digest

PRIMARY = "https://archive.openkylin.top/openkylin"
MIRRORS = [PRIMARY, "https://mirror.nju.edu.cn/openkylin", "https://archive.build.openkylin.top/openkylin"]


def get(url):
    return subprocess.check_output(["curl", "-fsSL", "--proto", "=https", "--proto-redir", "=https",
                                    "--retry", "2", "--connect-timeout", "12", "--max-time", "120", url])


def matches_plan(base, keyring, directory, suite, arch, expected):
    indexes = {}
    for pocket in (suite, suite + "-security", suite + "-updates"):
        url = f"{base}/dists/{pocket}/InRelease"
        payload = signed_index(url, keyring, directory)
        indexes[url] = index_hashes(payload, pocket, arch, ("main", "cross", "pty"))
    return snapshot_digest(indexes) == expected


def observe(keyring, directory, mirrors_only=False):
    report = {"mirrors": {}, "discovered": [], "packages": {}}
    for base in MIRRORS:
        start = time.monotonic()
        try:
            payload = signed_index(f"{base}/dists/nile/InRelease", keyring, directory)
            index_hashes(payload, "nile", "amd64", ["main"])
            report["mirrors"][base] = dict(verified=True, seconds=round(time.monotonic()-start, 2),
                                           metadata_sha256=hashlib.sha256(payload.encode()).hexdigest())
        except (KeyError, ValueError, subprocess.CalledProcessError) as error:
            report["mirrors"][base] = dict(verified=False, seconds=round(time.monotonic()-start, 2), reason=str(error))
    if mirrors_only:
        return report
    listing = get(f"{PRIMARY}/dists/").decode()
    suites = sorted(set(re.findall(r'href="([a-z][a-z0-9.]+)/"', listing)))
    for suite in suites:
        try:
            meta = Parser().parsestr(signed_index(f"{PRIMARY}/dists/{suite}/InRelease", keyring, directory))
            valid = meta["Origin"] == "openKylin" and meta["Suite"] == suite
            report["discovered"].append(dict(suite=suite, verified=valid, architectures=meta["Architectures"]))
        except (ValueError, subprocess.CalledProcessError) as error:
            report["discovered"].append(dict(suite=suite, verified=False, reason=str(error)))
    wanted = set()
    for path in Path("config/profiles").glob("*.list"):
        wanted.update(path.read_text().splitlines())
    for suite in ("nile", "nile-security", "nile-updates"):
        base = f"{PRIMARY}/dists/{suite}"
        meta = signed_index(f"{base}/InRelease", keyring, directory)
        for arch in ("amd64", "arm64"):
            for path, digest in index_hashes(meta, suite, arch, ["main","cross","pty"]).items():
                compressed = get(f"{base}/{path}")
                if hashlib.sha256(compressed).hexdigest() != digest:
                    raise ValueError(f"Packages checksum mismatch: {base}/{path}")
                for paragraph in gzip.decompress(compressed).decode().split("\n\n"):
                    first = paragraph.partition("\n")[0]
                    if first.removeprefix("Package: ") not in wanted:
                        continue
                    pkg = Parser().parsestr(paragraph)
                    key = f"{suite}/{arch}/{pkg['Package']}"
                    report["packages"].setdefault(key, []).append([pkg["Version"], pkg.get("Pre-Depends",""), pkg.get("Depends","")])
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("keyring", type=Path)
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--mirrors-only", action="store_true")
    parser.add_argument("--match-plan", nargs=3, metavar=("SUITE", "ARCH", "SNAPSHOT"))
    parser.add_argument("--used-mirror", choices=MIRRORS[1:])
    args = parser.parse_args()
    if args.match_plan:
        with tempfile.TemporaryDirectory() as directory:
            for base in ([args.used_mirror] if args.used_mirror else MIRRORS[1:]):
                try:
                    if matches_plan(base, args.keyring, Path(directory), *args.match_plan):
                        print(base)
                        sys.exit(0)
                except (KeyError, ValueError, subprocess.CalledProcessError) as error:
                    print(f"Rejected mirror {base}: {error}", file=sys.stderr)
        sys.exit("Secondary signed indexes differ from the build plan")
    with tempfile.TemporaryDirectory() as directory:
        data = observe(args.keyring, Path(directory), args.mirrors_only)
    if args.previous and args.previous.is_file():
        old = json.loads(args.previous.read_text())["packages"]
        new = data["packages"]
        data["changed_packages"] = sorted(k for k in old.keys() | new.keys() if old.get(k) != new.get(k))
    json.dump(data, sys.stdout, indent=2)
