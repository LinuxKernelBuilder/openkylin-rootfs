"""Resume a draft release without replacing any asset, then check the public downloads."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile


def gh(*args):
    return subprocess.check_output(["gh", *args], text=True)


def digest(path):
    with path.open("rb") as stream:
        result = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(chunk)
        return "sha256:" + result.hexdigest()


def main():
    repo, tag = os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_REF_NAME"]
    if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag):
        raise ValueError("Invalid stable version tag")
    expected = {f"openkylin-rootfs-{arch}{suffix}.{ext}"
                for arch in ("amd64", "arm64") for suffix in ("", "-minimal")
                for ext in ("tar.gz", "manifest.tsv", "cdx.json", "sha256")}
    if {p.name for p in Path(".").iterdir()} != expected:
        raise ValueError("Release must have exactly the expected 16 assets")
    hashes = {name: digest(Path(name)) for name in expected}
    releases = json.loads(gh("api", "--paginate", "--slurp", f"repos/{repo}/releases?per_page=100"))
    matches = [item for page in releases for item in page if item["tag_name"] == tag]
    if not matches:
        gh("release", "create", tag, "-R", repo, "--verify-tag", "--draft", "--generate-notes", "--title", tag)
    def current():
        return json.loads(gh("release", "view", tag, "-R", repo, "--json", "assets,isDraft,isPrerelease"))
    def uploaded(state):
        names = set()
        for asset in state["assets"]:
            name = asset["name"]
            if name not in hashes or asset["digest"] != hashes[name] or asset["state"] != "uploaded":
                raise ValueError(f"Unexpected or conflicting published asset: {name}")
            names.add(name)
        return names
    state = current()
    if state["isPrerelease"]:
        raise ValueError("Existing tag has a prerelease")
    missing = sorted(expected - uploaded(state))
    if missing:
        if not state["isDraft"]:
            raise ValueError("Public release is incomplete")
        gh("release", "upload", tag, "-R", repo, *missing)
    if uploaded(current()) != expected:
        raise ValueError("Draft verification failed")
    if state["isDraft"]:
        gh("release", "edit", tag, "-R", repo, "--draft=false")
    with tempfile.TemporaryDirectory() as temp:
        for name in sorted(expected):
            dest = Path(temp) / name
            url = f"https://github.com/{repo}/releases/download/{tag}/{name}"
            subprocess.run(["curl", "-qfsSL", "--retry", "3", "--max-time", "300",
                            "--proto", "=https", "--proto-redir", "=https", url, "-o", dest], check=True)
            if digest(dest) != hashes[name]:
                raise ValueError(f"Public download digest mismatch: {name}")


if __name__ == "__main__":
    main()
