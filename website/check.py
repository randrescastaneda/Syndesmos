"""Check links, asset boundaries and generated examples without network access."""
import json
import os
import re
import shlex
import runpy
import subprocess
import sys
from hashlib import sha256
from pathlib import Path
from importlib.metadata import version
from html import escape, unescape
from html.parser import HTMLParser
from urllib.parse import urlsplit

from syndesmos.cli import COMMANDS, parse

root = Path(__file__).resolve().parents[1] / "dist/site"
pages = {}
class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.ids, self.links = set(), []
        self.path = path
        self.raw = path.read_text(encoding="utf8")
        self.feed(self.raw)

    def handle_starttag(self, tag, pairs):
        attrs = dict(pairs)
        if "id" in attrs:
            anchor = attrs["id"]
            assert anchor not in self.ids, (self.path, anchor)
            self.ids.add(anchor)
        for key in ("href", "src", "data-search"):
            if key in attrs:
                self.links.append(attrs[key])

for name in ("index", "docs", "examples", "use-cases", "reference"):
    pages[name + ".html"] = Page(root / (name + ".html"))
assets = {"style.css", "app.js", "knot.js", "logo.svg", "search.json"}
assert set(p.name for p in root.iterdir()) == assets | pages.keys()
for name, page in pages.items():
    assert not any(x in page.raw for x in ("@@", str(root.parent.parent), "/home/runner/", "/Users/", "file://", "ghp_"))
    for link in page.links:
        u = urlsplit(link)
        if u.scheme == "https":
            continue
        target = u.path or name
        assert target in pages or target in assets, (name, link)
        if target in assets:
            digest = sha256((root/target).read_bytes()).hexdigest()[:16]
            assert u.query == "v=" + digest, (name, link)
        if u.fragment:
            assert u.fragment in pages[target].ids, (name, link)
# A visitor must be able to find the release ZIP without a CI account.
repo = "https://github.com/randrescastaneda/Syndesmos"
docs = pages["docs.html"]
assert repo + "/releases/latest" in docs.links
assert repo + "/actions/workflows/tests.yml" in docs.links, "Identify the optional offline wheel"
assert "Source code (zip)" in docs.raw
for name, page in pages.items():
    assert repo in page.links, name
    assert not re.search(r"private (?:release|repository)|access required|lack repository access",
                         page.raw, re.I), f"Obsolete access restriction on {name}"

# The entire prompt must fit inside the snippet copied by the button.
source = (root.parents[1] / "README.md").read_text(encoding="utf8")
prompt = source.split("<!-- install-prompt -->\n```text\n", 1)[1].split("\n```", 1)[0]
assert f'<code>{escape(prompt, quote=False)}</code>' in pages["docs.html"].raw, "Incomplete install prompt"
for page in pages.values():
    for mode in ("agent", "terminal"):
        assert f'data-choice="{mode}"' in page.raw
        for body in re.findall(r'<section id="[^"]+">(.*?)</section>', page.raw, re.S):
            if 'class="snippet"' in body:
                assert f'data-mode="{mode}"' in body, (page.path, mode, body[:80])
assert "survey.py:13" in pages["examples.html"].raw and "survey.py:20" in pages["examples.html"].raw

# Keep setup, workspace examples and search aligned with the installed release.
assert f'<code>{escape(prompt, quote=False)}</code>' in pages['index.html'].raw
assert 'setup-agent' in pages['reference.html'].ids
reference = pages["reference.html"]
release = "v" + version("syndesmos")
assert release + " guide</span> Install stable" in pages["index.html"].raw
assert repo + "/releases/tag/" + release in docs.links
assert "release candidate" not in docs.raw and "Until publication" not in source
assert release + " or newer" in prompt
assert release in reference.raw
assert {"cmd-init", "cmd-context", "cmd-search", "cmd-graph"} <= reference.ids
expected = {"cmd-" + name: ["-m", "syndesmos", name] for name in COMMANDS}
expected["setup-agent"] = ["scripts/setup_agent.py"]
assert set(expected) == {k for k in reference.ids if k.startswith("cmd-") or k == "setup-agent"}
for anchor, command in expected.items():
    help_text = subprocess.check_output(
        [sys.executable, "-I", *command, "--help"], cwd=root.parents[1],
        text=True, encoding="utf8", env={**os.environ, "COLUMNS":"78", "NO_COLOR":"1"})
    section = reference.raw.split(f'<section id="{anchor}">', 1)[1].split("</section>", 1)[0]
    assert f'<code>{escape(help_text.strip(), quote=False)}</code>' in section, anchor
for name in ('examples.html', 'use-cases.html'):
    assert 'callers total --workspace survey' in pages[name].raw
    assert '.venv/' not in pages[name].raw
assert 'refresh --workspace research' in pages['docs.html'].raw
entries = json.loads((root/'search.json').read_text(encoding='utf8'))
assert {"reference.html#" + key for key in expected} <= {entry[2] for entry in entries}
for category, title, url, body in entries:
    target, anchor = url.split('#')
    assert anchor in pages[target].ids and title and body, url

# Validate syntax only. Never execute arbitrary instructions from a guide.
installer = runpy.run_path(str(root.parents[1] / "scripts/setup_agent.py"))["make_parser"]()
checked = 0
for page in pages.values():
    for snippet in re.findall(r"<pre[^>]*><code>(.*?)</code></pre>", page.raw, re.S):
        for line in unescape(snippet).splitlines():
            if line.startswith("python3 -I scripts/setup_agent.py "):
                installer.parse_args(shlex.split(line)[3:])
                checked += 1
            elif line.startswith("syndesmos ") and line != "syndesmos --version":
                parse(shlex.split(line.split(" | ", 1)[0])[1:])
                checked += 1
assert checked > 0
print(f"Checked {len(pages)} pages, {sum(len(p.links) for p in pages.values())} links, "
      f"{checked} command lines and the public artifact inventory.")
