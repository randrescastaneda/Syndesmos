"""Small local checks for the optional refresh measurements."""

import tempfile
import unittest
from pathlib import Path

from benchmarks import profile_refresh as profile


class RefreshProfile(unittest.TestCase):
    def test_measures_whole_commands_and_work(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder).resolve()
            root = base / "project"
            root.mkdir()
            (root / "main.py").write_bytes(b"def work(): return work() + 1\n")
            (root / "other.py").write_bytes(b"def other(): pass\n")
            result = profile.measure(root, "main.py", "work", 2)
            steps = result["steps"]
            self.assertEqual(steps["cold"]["parses"], 2)
            self.assertEqual(steps["unchanged"]["parses"], 0)
            self.assertEqual(steps["unchanged"]["rows_written"], 0)
            self.assertEqual(steps["edit"]["parses"], 1)
            self.assertEqual(steps["edit"]["reads"], 4)
            self.assertEqual(steps["edit"]["definitions_prepared"], 2)
            self.assertEqual(steps["edit"]["linked_sites"], 1)
            self.assertGreater(steps["edit"]["rows_written"], 0)
            self.assertEqual(steps["add"]["parses"], 1)
            self.assertEqual(steps["delete"]["parses"], 0)
            for command in ("callers", "context"):
                self.assertEqual(steps[command]["reads"], 2)
                self.assertEqual(steps[command]["rows_written"], 0)
                self.assertTrue(steps[command]["plans"])
                self.assertEqual(len(result["warm"][command]["samples_ms"]), 2)
                self.assertEqual(
                    result["warm"][command]["p95_ms"],
                    max(result["warm"][command]["samples_ms"]),
                )
                self.assertGreater(steps[command]["ms"]["startup"], 0)
                self.assertGreater(steps[command]["ms"]["output_json"], 0)
            self.assertNotIn(str(root), str(result))
