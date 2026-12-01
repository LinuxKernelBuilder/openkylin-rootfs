import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("release_assets", "scripts/release-assets.py")
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


class ReleaseRecovery(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(tmp.name)
        self.files = {}
        for arch in ("amd64", "arm64"):
            for suffix in ("", "-minimal"):
                for ext in ("tar.gz", "cdx.json", "manifest.tsv", "sha256"):
                    name = f"openkylin-rootfs-{arch}{suffix}.{ext}"
                    Path(name).write_text(name)
                    self.files[name] = dict(name=name, state="uploaded", digest=release.digest(Path(name)))
        env = patch.dict(os.environ, GITHUB_REPOSITORY="owner/repo", GITHUB_REF_NAME="v1.2.3")
        env.start()
        self.addCleanup(env.stop)

    def test_resume_partial_draft_then_repeat(self):
        uploaded = dict(self.files)
        missing, _ = uploaded.popitem()
        state = dict(isDraft=True, isPrerelease=False)
        def gh(*args):
            if args[0] == "api":
                return '[[{"tag_name":"v1.2.3"}]]'
            if args[1] == "view":
                return json.dumps(dict(state, assets=list(uploaded.values())))
            if args[1] == "upload":
                self.assertEqual(args[5:], (missing,))
                uploaded[missing] = self.files[missing]
            elif args[1] == "edit":
                self.assertTrue(state["isDraft"])
                state["isDraft"] = False
            else:
                self.fail(args)
        def public_download(cmd, **kwargs):
            name = cmd[-3].split("/")[-1]
            Path(cmd[-1]).write_bytes(Path(name).read_bytes())
        with patch.object(release, "gh", side_effect=gh), patch.object(release.subprocess, "run", side_effect=public_download) as fetch:
            release.main()
            release.main()
            self.assertEqual(fetch.call_count, 32)

    def test_existing_digest_conflict_stops(self):
        asset = dict(next(iter(self.files.values())), digest="sha256:invalid")
        with patch.object(release, "gh", side_effect=['[[{"tag_name":"v1.2.3"}]]',
                json.dumps(dict(isPrerelease=False,isDraft=True,assets=[asset]))]) as gh:
            with self.assertRaisesRegex(ValueError, "conflicting"):
                release.main()
            self.assertEqual(gh.call_count, 2)
