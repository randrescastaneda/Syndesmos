"""Product instructions should lead to the shipped skill from a clean machine."""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class AgentPrompt(unittest.TestCase):
    def test_agent_can_start_without_a_checkout(self):
        readme = (ROOT / "README.md").read_text(encoding="utf8")
        text = readme.split("<!-- install-prompt -->\n```text\n", 1)[1].split("\n```", 1)[0]
        self.assertIn("https://github.com/randrescastaneda/Syndesmos", text)
        self.assertIn("latest stable", text)
        self.assertNotIn("--sample", text)
        skill = (ROOT / "src/syndesmos/SKILL.md").read_text(encoding="utf8")
        for item in ("exact requested tag", "ZIP", "scripts/setup_agent.py check --json",
                     "install --json", "--client codex", "--client claude", "demo"):
            self.assertIn(item, skill)

    def test_candidate_is_distinct_from_stable(self):
        import tomllib

        metadata = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf8"))
        version = metadata["project"]["version"]
        self.assertNotEqual(version, "0.2.0")
        readme = (ROOT / "README.md").read_text(encoding="utf8")
        prompt = readme.split("<!-- install-prompt -->\n```text\n", 1)[1].split("\n```", 1)[0]
        self.assertIn("version", prompt)
        self.assertIn("v" + version, readme)
        notes = (ROOT / "docs/RELEASE.md").read_text(encoding="utf8")
        self.assertIn("v" + version, notes)
        for dependency in metadata["project"]["optional-dependencies"]["stata"]:
            self.assertIn(dependency.rsplit("@", 1)[1], notes)
