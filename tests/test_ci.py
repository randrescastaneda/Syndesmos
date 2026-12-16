"""CI must err on the side of testing a change."""
import unittest

from scripts.ci_scope import docs_only, platforms, verify_version


class Scope(unittest.TestCase):
    def test_only_known_documentation_skips_integration(self):
        docs = [b"README.md", b"docs/guide.md", b"website/docs.txt"]
        self.assertTrue(docs_only(docs))
        self.assertFalse(docs_only([]))
        for path in (b"src/syndesmos/SKILL.md", b"examples/example.py", b"tests/test_ci.py",
                     b".github/workflows/tests.yml", b"docs/helper.py", b"pyproject.toml",
                     b"benchmarks/pip-sites.csv", b"unknown/file.md"):
            with self.subTest(path=path):
                self.assertFalse(docs_only(docs + [path]))

    def test_release_adds_platforms_without_losing_regular_coverage(self):
        regular = set(platforms(False))
        release = set(platforms(True))
        self.assertLess(regular, release)
        for system in ("ubuntu-latest", "windows-latest", "macos-latest"):
            self.assertIn((system, "3.11"), regular)
            for version in ("3.13", "3.15"):
                self.assertIn((system, version), release)

    def test_release_tag_must_match(self):
        verify_version("v0.1.0", "0.1.0")
        with self.assertRaises(SystemExit):
            verify_version("v0.1.1", "0.1.0")
