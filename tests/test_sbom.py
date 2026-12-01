import tempfile
from pathlib import Path
import unittest
from scripts.sbom import inventory


class Inventory(unittest.TestCase):
    def test_encoded_epoch_and_arch(self):
        with tempfile.TemporaryDirectory() as t:
            manifest = Path(t, "packages.tsv")
            manifest.write_text("a-pkg\t1:2+3\tarm64\n")
            result = inventory(manifest, "a"*64)
            self.assertEqual(result["components"][0]["purl"], "pkg:deb/openkylin/a-pkg@1%3A2%2B3?arch=arm64")
            self.assertEqual(result["metadata"]["component"]["hashes"][0]["content"], "a"*64)
