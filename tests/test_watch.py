import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from syndesmos import store


class WatchTests(unittest.TestCase):
    def test_reconcile_peers(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            a, b = base / "a", base / "b"
            db = base / "index"
            a.mkdir()
            b.mkdir()
            store.run(db, a, projects=[b])
            target = b / "target.py"
            target.write_bytes(b"def f(): pass")
            command = [
                sys.executable,
                "-m",
                "syndesmos",
                "watch",
                "--db",
                db,
                "--interval",
                "0.1",
                "--json",
            ]
            with subprocess.Popen(command, cwd=base, stdout=subprocess.DEVNULL) as proc:

                def wait_for(status):
                    end = time.monotonic() + 15
                    while time.monotonic() < end:
                        self.assertIsNone(proc.poll())
                        if store.run(db, name="f")["status"] == status:
                            return
                        time.sleep(0.1)
                    self.fail(status)

                try:
                    wait_for("ok")
                    target.write_bytes(b"break")
                    wait_for("stale")
                    (a / "new.py").write_bytes(b"def f(): pass")
                    target.write_bytes(b"def f(): pass")
                    wait_for("ambiguous")
                    target.unlink()
                    wait_for("ok")
                    self.assertEqual(store.run(db), store.run(base / "clean", a, projects=[b]))
                finally:
                    if proc.poll() is None:
                        proc.terminate()
