"""Check links, asset boundaries and generated examples without network access."""
from hashlib import sha256
from pathlib import Path
from html import escape
from html.parser import HTMLParser
from urllib.parse import urlsplit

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
# The entire prompt must fit inside the snippet copied by the button.
source = (root.parents[1] / "README.md").read_text(encoding="utf8")
prompt = source.split("<!-- install-prompt -->\n```text\n", 1)[1].split("\n```", 1)[0]
assert f'<code>{escape(prompt, quote=False)}</code>' in pages["docs.html"].raw, "Incomplete install prompt"
assert "survey.py:13" in pages["docs.html"].raw and "survey.py:20" in pages["docs.html"].raw
assert len([k for k in pages["reference.html"].ids if k.startswith("cmd-")]) >= 19
print(f"Checked {len(pages)} pages, {sum(len(p.links) for p in pages.values())} links and the public artifact inventory.")
