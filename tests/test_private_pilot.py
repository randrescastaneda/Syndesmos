import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import check_private_pilot as pilot


class PilotTests(unittest.TestCase):
    def test_stage_uses_original_blobs_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "cacheit"
            source.mkdir()
            staged = source.parent / "staged"

            def git(*args, data=None):
                return (
                    subprocess.check_output(["git", "-C", source, *args], input=data)
                    .decode()
                    .strip()
                )

            git("init", "-q")
            (source / "sample.ado").write_bytes(b"original")
            git("add", "sample.ado")
            tree = git("write-tree")
            original = git("rev-parse", tree + ":sample.ado")
            alternate = git("hash-object", "-w", "--stdin", data=b"alternate")
            git("replace", original, alternate)
            (source / "other.ado").write_bytes(b"untracked")
            with patch.dict(pilot.INPUTS, {"cacheit": (tree, ("*.ado",))}):
                pilot.stage(source, staged)
            self.assertEqual(list(staged.iterdir()), [staged / "sample.ado"])
            self.assertEqual((staged / "sample.ado").read_bytes(), b"original")

    def test_missing_project_explains_required_pin(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(SystemExit, "cacheit.*bd84847"):
                pilot.stage(Path(tmp) / "cacheit", Path(tmp) / "staged")

    def test_missing_cli_explains_installation(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = subprocess.CompletedProcess([], 1, b"", b"untrusted output")
            with patch.object(pilot.subprocess, "run", return_value=missing):
                with self.assertRaisesRegex(SystemExit, "python -I -m syndesmos demo"):
                    pilot.trial(Path(tmp), "python")
