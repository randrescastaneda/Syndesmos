"""Plan Tests from the checked-out merge result or the whole main push."""
import json
import os
import re
import subprocess
import tomllib
from pathlib import Path


def docs_only(paths):
    return bool(paths) and all(
        p.startswith(b"website/")
        or (p.endswith(b".md") and (b"/" not in p or p.startswith(b"docs/")))
        for p in paths
    )


def changed_paths(base):
    # A force-push can make the previous tip unreachable. Fall back to full CI.
    if not re.fullmatch("[0-9a-f]{40}", base):
        return []
    diff = subprocess.run(
        ["git", "diff", "--no-renames", "--name-only", "-z", base, "HEAD", "--"],
        stdout=subprocess.PIPE,
    )
    return diff.stdout.split(b"\0")[:-1] if diff.returncode == 0 else []


def platforms(extended):
    for system in ("ubuntu-latest", "windows-latest", "macos-latest"):
        yield system, "3.11"
        if system == "ubuntu-latest" or extended:
            yield system, "3.13"
            yield system, "3.15"
        if system == "ubuntu-latest":
            yield system, "3.14"
    # The adapters job covers Python 3.12.


def verify_version(tag, version):
    if tag != f"v{version}":
        raise SystemExit("Release tag must equal v followed by the pyproject.toml version")


def main():
    event = os.environ["GITHUB_EVENT_NAME"]
    tag = os.environ["GITHUB_REF"].startswith("refs/tags/")
    extended = tag or event in {"release", "workflow_dispatch"}
    if tag or event == "release":
        project = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))["project"]
        verify_version(os.environ["GITHUB_REF_NAME"], project["version"])
    full = extended or not docs_only(changed_paths(os.environ.get("BASE_SHA", "")))
    matrix = [{"os": system, "python": version} for system, version in platforms(extended)]
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        print(f"full={str(full).lower()}", file=output)
        print(f"extended={str(extended).lower()}", file=output)
        print(f"matrix={json.dumps(matrix)}", file=output)
    print("Extended validation" if extended else "Integration" if full else "Documentation")


if __name__ == "__main__":
    main()
