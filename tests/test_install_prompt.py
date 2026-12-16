"""Keep the copyable first-use instructions in sync with the website."""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def prompt(path):
    content = (ROOT / path).read_text(encoding="utf8")
    start = "<!-- install-prompt -->\n```text\n"
    return content.split(start, 1)[1].split("\n```", 1)[0]


class AgentPrompt(unittest.TestCase):
    def test_agent_can_start_without_a_checkout(self):
        text = prompt("README.md")
        self.assertEqual(text, prompt("docs/AGENT_SETUP.md"))
        for item in (
            "https://github.com/randrescastaneda/Syndesmos",
            "latest stable",
            "exact tag",
            "ZIP",
            "scripts/setup_agent.py",
            "check --json",
            "install",
            "--sample",
            "survey.py:13",
            "survey.py:20",
        ):
            self.assertIn(item, text)
        self.assertNotRegex(text, r"\b[0-9a-f]{40}\b")
        self.assertNotIn("preview commit", text)
        self.assertNotIn("/heads/main", text)
