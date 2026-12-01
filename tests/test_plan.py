import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import plan


def release(suite, arm="2", amd="1"):
    entries = [
        f" {digit * 64} 10 {component}/binary-{arch}/Packages.gz"
        for component in ["main", "cross", "pty"]
        for arch, digit in [("amd64", amd), ("arm64", arm)]
    ]
    return "\n".join(["Origin: openKylin", f"Suite: {suite}", "Architectures: amd64 arm64",
                      "SHA256:", *entries])


class Planner(unittest.TestCase):
    config = json.loads(Path("config/targets.json").read_text())

    def test_filters(self):
        self.assertEqual(len(plan.targets(self.config, "all", "all", "all")), 4)
        rows = plan.targets(self.config, "nile", "arm64", "minimal")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["runner"], "ubuntu-24.04-arm")
        for args in [("other", "all", "all"), ("all", "riscv64", "all"), ("all", "all", "../")]:
            with self.assertRaises(ValueError):
                plan.targets(self.config, *args)

    def test_reject_mislabelled_or_incomplete_index(self):
        for sample in [release("other"), release("nile").replace("main/binary-amd64", "main/binary-other"),
                       release("nile").replace("1" * 64, "short")]:
            with self.assertRaises((KeyError, ValueError)):
                plan.index_hashes(sample, "nile", "amd64", ["main"])

    def test_skip_only_verified_and_changed_arch(self):
        rows = plan.targets(self.config, "nile", "all", "all")
        with tempfile.TemporaryDirectory() as d, patch.object(plan, "signed_index") as read:
            read.side_effect = lambda url, *_: release(url.split("/")[-2])
            with patch.object(plan, "verified_artifact", return_value=None):
                first = plan.plan(rows, Path("key"), Path(d), True)
            self.assertEqual(len(first), 4)
            previous = {row["artifact"] for row in first}
            with patch.object(plan, "verified_artifact", side_effect=lambda key: "previous" if key in previous else None):
                self.assertEqual(plan.plan(rows, Path("key"), Path(d), True), [])
                read.side_effect = lambda url, *_: release(url.split("/")[-2], arm="3")
                changed = plan.plan(rows, Path("key"), Path(d), True)
                self.assertEqual([r["arch"] for r in changed], ["arm64", "arm64"])
                self.assertEqual(len(plan.plan(rows, Path("key"), Path(d), False)), 4)


class Diagnosis(unittest.TestCase):
    def test_integrity_precedes_retry(self):
        spec = importlib.util.spec_from_file_location("ci_stage", "scripts/ci-stage.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertEqual(module.classify("connection timed out"), "upstream network")
        self.assertEqual(module.classify("NO_PUBKEY\nconnection timed out"), "signature or checksum")
        self.assertEqual(module.classify("Failed smoke test"), "unclassified failure")
