#!/usr/bin/env python3
"""Plan native builds from checked-in targets and authenticated APT metadata."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from email.parser import Parser
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone


def output(*cmd):
    return subprocess.check_output(cmd, text=True).strip()


def targets(config, release, arch, profile):
    rows = [
        dict(release=r, arch=a, profile=p, runner=runner)
        for r, settings in config.items() if release in ("all", r)
        for a, runner in settings["runners"].items() if arch in ("all", a)
        for p in settings["profiles"] if profile in ("all", p)
    ]
    if not rows:
        raise ValueError(f"No supported target for {release}/{arch}/{profile}")
    return rows


def index_hashes(payload, suite, arch, components):
    fields = Parser().parsestr(payload)
    if fields["Origin"] != "openKylin" or fields["Suite"] != suite:
        raise ValueError(f"Unexpected archive identity for {suite}")
    if fields["Valid-Until"] and parsedate_to_datetime(fields["Valid-Until"]) <= datetime.now(timezone.utc):
        raise ValueError(f"Expired release metadata for {suite}")
    if arch not in fields["Architectures"].split():
        raise ValueError(f"{suite} does not advertise {arch}")
    entries = {}
    for line in fields["SHA256"].splitlines():
        if line.strip():
            digest, size, path = line.split()
            if not re.fullmatch(r"[a-f0-9]{64}", digest) or not size.isdecimal() or path in entries:
                raise ValueError(f"Invalid SHA256 entry in {suite}: {path}")
            entries[path] = digest
    names = [f"{c}/binary-{arch}/Packages.gz" for c in components]
    # Include architecture-independent indexes if the archive publishes them separately.
    names += [f"{c}/binary-all/Packages.gz" for c in components if f"{c}/binary-all/Packages.gz" in entries]
    return {name: entries[name] for name in names}


def signed_index(url, keyring, directory):
    signed = directory / "InRelease"
    subprocess.run(["curl", "-fsSL", "--retry", "2", "--max-time", "60",
                    "--proto", "=https", "--proto-redir", "=https", "-o", signed, url], check=True)
    return output("gpgv", "--keyring", keyring.resolve(), "--output", "-", signed)


def verified_artifact(name):
    repo = os.environ["GITHUB_REPOSITORY"]
    branch = os.environ["GITHUB_REF_NAME"]
    assets = json.loads(output("gh", "api", f"repos/{repo}/actions/artifacts?name={name}"))
    for asset in assets["artifacts"]:
        origin = asset["workflow_run"]
        if asset["expired"] or asset["name"] != name or origin["head_branch"] != branch:
            continue
        run = json.loads(output("gh", "api", f"repos/{repo}/actions/runs/{origin['id']}"))
        if (run["event"] in {"schedule", "workflow_dispatch"} and run["conclusion"] == "success"
                and run["head_repository"]["full_name"] == repo
                and run["path"] == ".github/workflows/build-rootfs.yml"):
            return f"{run['html_url']}/artifacts/{asset['id']}"
    return None


def input_paths(profile):
    paths = ["build.sh", "config/hooks.chroot", "config/keys", "config/profiles/base.list",
             "scripts/fetch-keyring.sh", "scripts/tool-versions.sh", "scripts/catalogue.py", "scripts/sbom.py", "scripts/plan.py", "scripts/ci-stage.py",
             "tests/smoke.sh", "tests/containers.sh", ".github/workflows/native.yml"]
    if profile == "standard":
        paths.append("config/profiles/standard.list")
    return paths


def source_epoch(profile):
    return output("git", "log", "-1", "--format=%ct", "--", *input_paths(profile))


def build_inputs(profile, revision="HEAD"):
    return output("git", "ls-tree", "-r", revision, "--", *input_paths(profile))


def snapshot_digest(indexes):
    suites = {url.split("/")[-2]: hashes for url, hashes in indexes.items()}
    return hashlib.sha256(json.dumps(suites, sort_keys=True).encode()).hexdigest()


def plan(rows, keyring, directory, incremental, candidates=None, tools_dir=None):
    trees = {p: build_inputs(p) for p in {row["profile"] for row in rows}}
    metadata = {}
    selected = []
    for row in rows:
        release, arch, profile = (row[k] for k in ("release", "arch", "profile"))
        config = output("./build.sh", "--release", release, "--arch", arch, "--profile", profile, "--print-config")
        sources = [line.split() for line in config.splitlines() if line.startswith("deb ")]
        assert sources, "No APT sources configured"
        indexes = {}
        for _, _, archive, suite, *components in sources:
            url = f"{archive}/dists/{suite}/InRelease"
            if url not in metadata:
                metadata[url] = signed_index(url, keyring, directory)
            indexes[url] = index_hashes(metadata[url], suite, arch, components)
        versions = (tools_dir / (arch + ".txt")).read_text() if tools_dir else None
        snapshot = snapshot_digest(indexes)
        inputs = json.dumps([row, config, trees[profile], source_epoch(profile), versions, indexes], sort_keys=True).encode()
        digest = hashlib.sha256(inputs).hexdigest()
        name = f"{release}-{arch}-{profile}"
        artifact = f"monitor-{name}-{digest}" if incremental else name
        previous = verified_artifact(artifact) if incremental else None
        if candidates is not None:
            candidates.append(dict(row, artifact=artifact, fingerprint=digest, url=previous))
        summary = os.environ.get("GITHUB_STEP_SUMMARY")
        if summary:
            with open(summary, "a") as report:
                status = f"[reuse tested artifact]({previous})" if previous else "build and test"
                print(f"- {name}: {status} (`{digest[:12]}`)", file=report)
        if not previous:
            selected.append(dict(row, artifact=artifact, fingerprint=digest, source_snapshot=snapshot))
    return selected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("release", "arch", "profile"):
        parser.add_argument("--" + field, default="all")
    parser.add_argument("--keyring", type=Path)
    parser.add_argument("--source-epoch", action="store_true")
    parser.add_argument("--incremental", action="store_true")
    parser.add_argument("--matrix-file", type=Path)
    parser.add_argument("--candidate-file", type=Path)
    parser.add_argument("--tools-dir", type=Path)
    args = parser.parse_args()
    if args.source_epoch:
        if args.profile not in ("standard", "minimal"):
            parser.error("Select one profile to compute its source timestamp")
        print(source_epoch(args.profile))
        return
    if not args.keyring:
        parser.error("--keyring required")
    if args.incremental and not args.tools_dir:
        parser.error("Incremental selection requires --tools-dir")
    config = json.loads(Path("config/targets.json").read_text())
    rows = targets(config, args.release, args.arch, args.profile)
    with tempfile.TemporaryDirectory() as directory:
        candidates = []
        matrix = plan(rows, args.keyring, Path(directory), args.incremental, candidates, args.tools_dir)
        if args.candidate_file:
            args.candidate_file.write_text(json.dumps(candidates))
    result = json.dumps({"include": matrix}, separators=(",", ":"))
    if args.matrix_file:
        args.matrix_file.write_text(result + "\n")
    print(result)


if __name__ == "__main__":
    main()
