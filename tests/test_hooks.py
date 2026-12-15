import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from syndesmos import store


class HookTests(unittest.TestCase):
    def test_clients(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home with spaces"
            root = home / "project"
            root.mkdir(parents=True)
            file = root / "survey.py"
            file.write_bytes(b"def total(): pass\ndef report(): total() # PRIVATE_MARKER")
            db = home / "state dir/map.sqlite"
            store.run(db, root)
            for client, relative in [
                ("codex", ".codex/hooks.json"),
                ("claude", ".claude/settings.json"),
            ]:
                settings = home / relative
                settings.parent.mkdir()
                original = {
                    "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "echo ok"}]}]}
                }
                if client == "claude":
                    original["permissions"] = {"allow": []}
                settings.write_text(json.dumps(original), encoding="utf8")

                def configure(action):
                    subprocess.run(
                        [
                            sys.executable,
                            "-m",
                            "syndesmos",
                            action,
                            "--home",
                            home,
                            "--client",
                            client,
                            "--db",
                            db,
                        ],
                        cwd=home,
                        check=True,
                        capture_output=True,
                    )

                configure("install")
                configure("install")
                config = json.loads(settings.read_text(encoding="utf8"))
                self.assertEqual(len(config["hooks"]["UserPromptSubmit"]), 1)
                command = config["hooks"]["UserPromptSubmit"][0]["hooks"][0]["command"]

                def fire(event, cwd=root):
                    payload = dict(
                        hook_event_name=event, cwd=str(cwd), prompt="PRIVATE_PROMPT edit total"
                    )
                    raw = subprocess.check_output(
                        command,
                        shell=True,
                        cwd=home,
                        input=json.dumps(payload),
                        text=True,
                        timeout=15,
                    )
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

    def test_peer_context_and_stale_edit(self):
        from syndesmos.hooks import handle

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            db = base / "map"
            for member in ("a", "b"):
                (base / member).mkdir()
            source = base / "b" / "test_peer.py"
            source.write_bytes(b"def total(): pass\ndef check_total(): total()")
            store.run(db, base / "a", projects=[base / "b"])
            payload = {
                "cwd": str(base / "a"),
                "hook_event_name": "UserPromptSubmit",
                "prompt": "What uses total.",
            }
            self.assertIn("check_total", str(handle(db, payload)))
            source.write_bytes(b"break")
            self.assertIn("stale", str(handle(db, payload)))
            self.assertNotIn("check_total", str(handle(db, payload)))

    def test_edited_hook_and_exact_match(self):
        from unittest.mock import patch

        from syndesmos import hooks

        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp).resolve()
            root = home / "src"
            root.mkdir()
            db = home / "state"
            source = root / "fixture.py"
            source.write_text(
                "".join(f"def x{i}(): pass\n" for i in range(6))
                + "def total(): pass\ndef caller(): total()",
                encoding="utf8",
            )
            store.run(db, root)
            payload = dict(
                cwd=str(root),
                hook_event_name="UserPromptSubmit",
                prompt="What calls total in fixture.py?",
            )
            self.assertIn("caller", str(hooks.handle(db, payload)))
            real_query = hooks.query

            def refresh(*args, **kwargs):
                source.write_bytes(b"def changed(): pass")
                store.run(db, root)
                return real_query(*args, **kwargs)

            with patch.object(hooks, "query", refresh):
                self.assertEqual(hooks.handle(db, payload), {})
            hooks.configure(db, "codex", home, True)
            settings = home / hooks.SETTINGS["codex"]
            data = json.loads(settings.read_bytes())
            group = data["hooks"]["Stop"][0]
            group["hooks"][0]["timeout"] = 20
            other = {"type": "command", "command": "echo other"}
            group["hooks"].append(other)
            settings.write_text(json.dumps(data), encoding="utf8")
            self.assertFalse(hooks.configure(db, "codex", home, True)["changed"])
            hooks.configure(db, "codex", home, False)
            self.assertEqual(
                json.loads(settings.read_bytes())["hooks"], {"Stop": [{"hooks": [other]}]}
            )
