import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from syndesmos import store


class HookTests(unittest.TestCase):
    def test_clients(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home with spaces"
            root = home / "project"
            root.mkdir(parents=True)
            file = root / "survey.py"
            file.write_bytes(b'def total(): pass\ndef report(): total() # PRIVATE_MARKER')
            db = home / "state dir/map.sqlite"
            store.run(db, root)
            for client, relative in [("codex", ".codex/hooks.json"), ("claude", ".claude/settings.json")]:
                settings = home / relative
                settings.parent.mkdir()
                original = {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "echo ok"}]}]}}
                if client == "claude":
                    original["permissions"] = {"allow": []}
                settings.write_text(json.dumps(original), encoding="utf8")

                def configure(action):
                    subprocess.run([sys.executable, "-m", "syndesmos", action, "--home", home,
                                    "--client", client, "--db", db], cwd=home, check=True,
                                   capture_output=True)

                configure("install")
                configure("install")
                config = json.loads(settings.read_text(encoding="utf8"))
                self.assertEqual(len(config["hooks"]["UserPromptSubmit"]), 1)
                command = config["hooks"]["UserPromptSubmit"][0]["hooks"][0]["command"]

                def fire(event, cwd=root):
                    payload = dict(hook_event_name=event, cwd=str(cwd), prompt="PRIVATE_PROMPT edit total")
                    raw = subprocess.check_output(command, shell=True, cwd=home, input=json.dumps(payload),
                                                  text=True, timeout=15)
                    self.assertNotIn("PRIVATE", raw)
                    self.assertNotIn(str(home), raw)
                    return json.loads(raw)

                self.assertEqual(fire("UserPromptSubmit", home), {})
                self.assertIn("snapshot", str(fire("SessionStart")))
                result = fire("UserPromptSubmit")["hookSpecificOutput"]
                self.assertEqual(result["hookEventName"], "UserPromptSubmit")
                self.assertIn("report", result["additionalContext"])
                self.assertLessEqual(len(result["additionalContext"]), 3000)
                file.write_bytes(b"def total(): pass\ndef updated(): total()")
                self.assertNotIn("report", str(fire("UserPromptSubmit")))
                fire("PostToolUse")
                self.assertIn("updated", str(fire("UserPromptSubmit")))
                configure("uninstall")
                configure("uninstall")
                self.assertEqual(json.loads(settings.read_text(encoding="utf8")), original)
                file.write_bytes(b"def total(): pass\ndef report(): total()")
                store.run(db, root)
