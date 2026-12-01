import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import sys

from scripts import plan

class Delivery(unittest.TestCase):
    def test_incremental_input_paths(self):
        with tempfile.TemporaryDirectory() as temp:
            def git(*args):
                subprocess.run(["git", *args], cwd=temp, check=True, capture_output=True)
            def commit(name):
                file = Path(temp, name)
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_text(str(file.stat().st_size) if file.exists() else "package")
                git("add", ".")
                git("-c", "user.name=CI", "-c", "user.email=ci@example.invalid", "commit", "-m", name)
            git("init")
            before = os.getcwd()
            try:
                os.chdir(temp)
                commit("config/profiles/base.list")
                minimal, standard = plan.build_inputs("minimal"), plan.build_inputs("standard")
                commit("README.md")
                self.assertEqual(plan.build_inputs("minimal"), minimal)
                self.assertEqual(plan.build_inputs("standard"), standard)
                commit("config/profiles/standard.list")
                self.assertEqual(plan.build_inputs("minimal"), minimal)
                self.assertNotEqual(plan.build_inputs("standard"), standard)
                commit("config/profiles/base.list")
                self.assertNotEqual(plan.build_inputs("minimal"), minimal)
            finally:
                os.chdir(before)

    def test_secondary_probe_after_primary_timeout(self):
        from test_plan import release
        with patch.dict(sys.modules, {"plan":plan}):
            from scripts import catalogue
        with patch.object(catalogue, "signed_index", side_effect=[
            subprocess.CalledProcessError(28, ["curl"]), release("nile"), release("nile")
        ]) as probe:
            data = catalogue.observe(Path("key"), Path("."), True)
        self.assertEqual(probe.call_count, len(catalogue.MIRRORS))
        self.assertEqual([m["verified"] for m in data["mirrors"].values()], [False, True, True])

    def test_mirror_must_match_every_pocket(self):
        from test_plan import release
        with patch.dict(sys.modules, {"plan": plan}):
            from scripts import catalogue
        base = catalogue.PRIMARY
        suites = ("nile", "nile-security", "nile-updates")
        indexes = {f"{base}/dists/{s}/InRelease": plan.index_hashes(release(s), s, "amd64", ["main","cross","pty"]) for s in suites}
        expected = plan.snapshot_digest(indexes)
        with patch.object(catalogue, "signed_index") as read:
            read.side_effect = [release(s) for s in suites]
            self.assertTrue(catalogue.matches_plan(catalogue.MIRRORS[1], None, None, "nile", "amd64", expected))
            read.side_effect = [release(s, amd="3" if s.endswith("updates") else "1") for s in suites]
            self.assertFalse(catalogue.matches_plan(catalogue.MIRRORS[1], None, None, "nile", "amd64", expected))
