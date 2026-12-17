"""Render the public documentation from curated copy and installed CLI help."""
from hashlib import sha256
from html import escape as esc, unescape
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import os
import re
import shutil
import subprocess
import sys
import tomllib

from syndesmos.cli import COMMANDS

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = ROOT / "dist/site"
REPO = "https://github.com/randrescastaneda/Syndesmos"
PAGES = {"index": "Overview", "docs": "Documentation", "examples": "Examples",
         "use-cases": "Use cases", "reference": "Reference"}
search = []

def read(path):
    return path.read_text(encoding="utf8")

def cli(*args, home=None):
    env = {**os.environ, "COLUMNS": "78", "NO_COLOR": "1"}
    if home:
        env.update(HOME=home, USERPROFILE=home)
    return subprocess.check_output(
        [sys.executable, "-I", "-m", "syndesmos", *args], cwd=ROOT,
        text=True, encoding="utf8", env=env
    ).strip()

def block(code, label="Terminal", copy=True):
    button = f'<button class="copy" aria-label="Copy {esc(label)}">Copy</button>' if copy else ""
    if copy and code.startswith(("syndesmos ", "python3 -I scripts/")):
        button = launcher_options() + button
        label = ""
    mode = "agent" if label == "Agent" else "terminal"
    attr = "" if label == "Output" else f' data-mode="{mode}"'
    return (f'<div class="snippet"{attr}><div class="cap">{esc(label)}{button}</div>'
            f'<pre tabindex="0"><code>{esc(code.strip(),quote=False)}</code></pre></div>')

def install_prompt():
    marker = "<!-- install-prompt -->\n```text\n"
    return read(ROOT/"README.md").split(marker, 1)[1].split("\n```", 1)[0].strip()

def starter():
    return (read(HERE / "start.html")
            .replace(":::PROMPT:::", block(install_prompt(), "Agent"))
            .replace(":::INSTALL:::", block("python3 -I scripts/setup_agent.py check", "Setup")
                     + block("python3 -I scripts/setup_agent.py install", "Setup")))

def launcher_options():
    return ('<label class="launcher"><span>Command format</span><select aria-label="Command format">'
            '<option value="standard">Standard CLI</option>'
            '<option value="unix">Managed · Mac/Linux</option>'
            '<option value="windows">Managed · PowerShell</option>'
            '</select></label>')

PROMPTS = {
    "updates": "Check whether Syndesmos is up to date.",
    "projects": "Preview updates to my registered Syndesmos projects.",
    "context": "What could break if I change NAME? Show the nearest calls, tests and gaps.",
    "search": "Where do we adjust household income for inflation? Check the matching source.",
    "graph": "Show a diagram of callers and dependencies of NAME.",
    "register": "Group my analysis and helpers folders as research.",
    "workspaces": "Which maps include this folder?",
    "index": "Map my current project.",
    "refresh": "Update this map and summarize the changes.",
    "symbols": "Where is deflate defined? Show every matching file and line.",
    "status": "Is my map current and what does it cover?",
    "skill": "Check whether the Syndesmos skill is installed for this agent.",
    "doctor": "Check which language tools are missing.",
    "demo": "Verify Syndesmos with its temporary demo.",
    "callers": "Who calls this function? Cite each location.",
    "callees": "Which functions and scripts does this one call?",
    "impact": "Which calculations might change if I edit this function?",
    "trace": "Where does this Stata variable come from?",
    "note": "Draft a note explaining this decision with supporting evidence.",
    "review": "Show me the draft. Wait for my explicit approval and reviewer name before recording approval.",
    "explain": "Why was this decision made? Check whether its evidence is current.",
    "import-run": "Import the sanitized event summary in run.json.",
    "runs": "List recorded scenarios and flag outdated runs.",
    "events": "Show the events in the run called present.",
    "watch": "Keep this map fresh until the end of this session."
}

def reference():
    help_text = subprocess.check_output(
        [sys.executable, "-I", "scripts/setup_agent.py", "--help"], cwd=ROOT,
        text=True, encoding="utf8", env={**os.environ, "COLUMNS":"78", "NO_COLOR":"1"})
    sections = [("setup-agent", "setup_agent.py",
        '<p>Use this script in the extracted release folder to install or maintain the engine. '
        'The <a href="docs.html#agent-install">installation guide</a> provides the exact command for each platform.</p>'
        + block(install_prompt(), "Agent") + block(help_text, "Managed installer", False))]
    for cmd, summary in COMMANDS.items():
        prompt = PROMPTS.get(cmd, f"Explain how to use syndesmos {cmd}. Show a safe example without running it.")
        help_text = cli(cmd, "--help")
        sections.append(("cmd-"+cmd, "syndesmos "+cmd,
                         f"<p>{esc(summary)}.</p>" + block(prompt, "Agent")
                         + block(help_text, f"syndesmos {cmd} --help", False)))
    return "Reference", "Check your installed version against the version above before using these options.", sections

def guide(name, values):
    source = read(HERE / (name + ".txt"))
    for key, value in values.items():
        source = source.replace("@@"+key, value)
    header, *parts = source.strip().split("\n## ")
    title, lead = header.split("\n", 1)
    sections = []
    for part in parts:
        head, body = part.split("\n", 1)
        anchor, heading = head.split(" ", 1)
        out = []
        for paragraph in body.strip().split("\n\n"):
            if paragraph == "[installer]":
                out.append(starter().replace("@@repo", REPO).replace("@@version", version))
            elif paragraph.startswith(":::"):
                label, code = paragraph[3:].split("\n", 1)
                out.append(block(code, label, label != "Output"))
            elif paragraph.startswith("Terminal only: "):
                line = re.sub(r"`([^`]+)`", r"<code>\1</code>", paragraph.removeprefix("Terminal only: "))
                out.append('<p data-mode="terminal">'+line+'</p>')
            elif paragraph.startswith("### "):
                out.append("<h3>"+esc(paragraph[4:])+"</h3>")
            else:
                line = re.sub(r"`([^`]+)`", r"<code>\1</code>", paragraph)
                out.append("<p>"+line+"</p>")
        sections.append((anchor, heading, "\n".join(out)))
    return title, lead, sections

def article(name, content):
    title, lead, sections = content
    aside = "".join(f'<a href="#{anchor}">{esc(heading)}</a>' for anchor,heading,_ in sections)
    body = ""
    for anchor, heading, html in sections:
        plain = " ".join(unescape(re.sub("<[^>]*>", " ", html)).split())
        search.append([PAGES[name],heading,name+".html#"+anchor,plain])
        body += f'<section id="{anchor}"><h2>{esc(heading)}</h2>{html}</section>'
    return (f'<div class="wrap reading {name}"><aside><small>On this page</small>'
            f'<button class="toc" aria-expanded="false" aria-controls="sections">On this page</button>'
            f'<div id="sections">{aside}</div></aside>'
            f'<article><small>Syndesmos &nbsp; / &nbsp; v{version}</small><h1>{esc(title)}</h1>'
            f'<p class="lead">{esc(lead)}</p>{body}</article></div>')

def diagram(lang, file, code, nodes, links, question, caption):
    # Coordinates are percentages. The same labels drive highlighting and the text alternative.
    paths = ""
    for start,end in links:
        x,y = nodes[start][:2]
        u,v = nodes[end][:2]
        m = (x+u)/2
        paths += (f'<path d="M{x*5} {y*2.4} C{m*5} {y*2.4} {m*5} {v*2.4} {u*5} {v*2.4}"/>')
    buttons = ""
    for i,(label,(x,y,lines,info)) in enumerate(nodes.items()):
        buttons += (f'<button style="left:{x}%;top:{y}%" aria-pressed="{str(i==0).lower()}" '
                    f'data-lines="{lines}" data-info="{esc(info)}">{esc(label)}</button>')
    rows = ""
    active = next(iter(nodes.values()))[2].split()
    for n,source in code:
        line = re.sub(r'\b(def|return|if|is|None|function|gen|NULL)\b', r'<b>\1</b>',esc(source,quote=False))
        line = re.sub(r'\b(report|total|deflate|baseline|real_welfare)\b',r'<i>\1</i>',line)
        selected = "selected" if str(n) in active else ""
        rows += f'<span class="{selected}" data-line="{n}"><em>{n}</em>{line}</span>'
    hidden = "" if lang=="python" else " hidden"
    return f'''<div class="lab" data-view="{lang}"{hidden}>
<div class="source"><div class="cap"><svg viewBox="0 0 24 24"><path d="M6 2h8l5 5v15H5V2zm8 0v6h5"/></svg>{file}</div><pre tabindex="0">{rows}</pre></div>
<div class="visual"><div class="cap"><svg viewBox="0 0 24 24"><circle cx="12" cy="5" r="3"/><circle cx="5" cy="19" r="3"/><circle cx="19" cy="19" r="3"/><path d="M12 8v4H5v4m7-4h7v4"/></svg>{caption}<span>Select a node</span></div>
<div class="graph"><svg viewBox="0 0 500 240" preserveAspectRatio="none" aria-hidden="true">{paths}</svg>{buttons}</div>
<p aria-live="polite">{esc(next(iter(nodes.values()))[3])}</p></div>
<div class="explain"><strong>{question}</strong><a href="examples.html#{lang}">View walkthrough</a></div></div>'''

def maps():
    def rows(file, start=1):
        return list(enumerate(read(ROOT/"examples"/file).splitlines(),1))[start-1:]
    return diagram("python","survey.py",rows("python/survey.py",12),{
        "total()":(74,31,"13 20","Both report and baseline call total. Only report uses the household’s actual transfers."),
        "report()":(24,63,"12 13 14 15 16","report calls total first. With CPI present, it also calls deflate."),
        "baseline()":(24,23,"19 20","baseline passes zero for transfers, so the result depends on labor alone."),
        "deflate()":(74,77,"16","When CPI is missing, report returns early and skips this call.")
    },[("report()","total()"),("report()","deflate()"),("baseline()","total()")],
    "Who calls total?","Call graph") + diagram("r","survey/R/report.R",rows("r/survey/R/report.R"),{
        "deflate()":(74,50,"4","The prices:: prefix points to the exported function in the prices package."),
        "report()":(24,50,"1 2 3 4","The survey package returns the nominal amount when cpi is NULL.")
    },[("report()","deflate()")],"Which package adjusts for prices?","Package call") + diagram(
        "stata","clean.do + deflate.do", list(enumerate([rows("stata/clean.do")[0][1],rows("stata/deflate.do")[0][1]],1)),{
        "real_welfare":(81,53,"2","The second statement divides welfare by CPI. The manifest sets file order."),
        "welfare":(45,34,"1 2","clean.do creates welfare. The next file uses it to compute real_welfare."),
        "labor":(14,18,"1","Labor enters the first calculation in clean.do."),
        "transfers":(14,52,"1","Transfers enter the sum alongside labor in clean.do."),
        "cpi":(46,80,"2","CPI enters in deflate.do as the denominator.")
    },[("labor","welfare"),("transfers","welfare"),("welfare","real_welfare"),("cpi","real_welfare")],
    "Which inputs determine real welfare?","Variable lineage")

if __name__ == "__main__":
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    for asset in ("style.css","app.js","knot.js","logo.svg"):
        shutil.copyfile(HERE/asset,OUT/asset)
    version = tomllib.loads(read(ROOT/"pyproject.toml"))["project"]["version"]
    assert cli("--version") == "syndesmos "+version, "Install the current checkout first"
    with TemporaryDirectory() as tmp:
        cli("register", "survey", "examples/python", home=tmp)
        cli("refresh", "--workspace", "survey", home=tmp)
        names = json.loads(cli("symbols", "--workspace", "survey", "--json", home=tmp))
        assert {s["name"] for s in names["symbols"]} == {"total", "deflate", "report", "baseline"}
        values = {"demo":cli("demo",home=tmp),
                  "callers":cli("callers","total","--workspace","survey",home=tmp),
                  "manifest":read(ROOT/"examples/stata/manifest.json").strip(),
                  "repo":REPO, "version":version}
    rendered = {}
    for name,label in PAGES.items():
        nav = ""
        for path,tab in PAGES.items():
            active = ' aria-current="page"' if path == name else ""
            nav += f'<a href="{path}.html"{active}>{tab}</a>'
        if name == "index":
            body = read(HERE/"index.html").replace("@@maps",maps())
            body = body.replace("@@prompt", esc(install_prompt(),quote=False))
            desc = "Map function calls and data dependencies across Python, R and Stata projects."
            title = "Syndesmos · Local code maps for Python, R and Stata"
        else:
            data = reference() if name=="reference" else guide(name, values)
            body, desc, title = article(name,data), data[1], label+" · Syndesmos"
        html = read(HERE/"layout.html")
        for key,value in dict(body=body,description=esc(desc),title=title,nav=nav,**values).items():
            html = html.replace("@@"+key,value)
        rendered[name] = html
    (OUT/"search.json").write_text(json.dumps(search,ensure_ascii=False),encoding="utf8")
    # A newly published page must never pick up a previous build's scripts or index.
    urls = {}
    for asset in OUT.iterdir():
        digest = sha256(asset.read_bytes()).hexdigest()[:16]
        urls[asset.name] = f"{asset.name}?v={digest}"
    for name, html in rendered.items():
        for asset, url in urls.items():
            html = html.replace(f'="{asset}"', f'="{url}"')
        (OUT/(name+".html")).write_text(html,encoding="utf8")
    print(f"Generated {len(PAGES)} pages for Syndesmos {version} and {len(search)} search entries")
