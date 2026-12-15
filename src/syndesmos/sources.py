"""Inventory selected sources without following links or reading excluded files."""

import hashlib
import json
import os
import re
from pathlib import Path

PRIVATE = re.compile(
    r"(^|[._-])(credentials?|secrets?|passwords?|tokens?|api[_-]?keys?|private[_-]?keys?)([._-]|$)",
    re.IGNORECASE,
)
SKIP = {"venv", "env", "__pycache__", "node_modules", "site-packages", "build", "dist"}


class Failure(Exception):
    def __init__(self, status, reason, **location):
        super().__init__(reason)
        self.status = status
        self.detail = {"reason": reason, **location}


def validate(root: Path, database: Path):
    if root == root.parent or Path.home().resolve().is_relative_to(root):
        raise Failure("invalid_path", "Select a project below the filesystem or home root")
    if database.is_relative_to(root):
        raise Failure("invalid_path", "Choose a database outside the project")
    if not root.is_dir() or root.resolve() != root:
        raise Failure("invalid_path", "Project directory missing or redirected")
    if (root / "pyvenv.cfg").exists():
        raise Failure("invalid_path", "Select a project outside the virtual environment")


def allowed(name):
    return not name.startswith(".") and not PRIVATE.search(name)


def scan_error(error):
    raise Failure("scan_error", "Cannot enumerate project directories") from error


def sources(root):
    for directory, dirs, files in os.walk(root, onerror=scan_error):
        base = Path(directory)
        if "pyvenv.cfg" in files:
            dirs.clear()
            continue
        dirs[:] = sorted(
            name
            for name in dirs
            if allowed(name)
            and name.lower() not in SKIP
            and not (base / name).is_symlink()
            and (base / name).resolve() == base / name
        )
        for name in sorted(files):
            if not allowed(name):
                continue
            if not (
                name.endswith(".py")
                or name.lower().endswith((".r", ".do", ".ado"))
                or name in {"NAMESPACE", "DESCRIPTION", "manifest.json"}
            ):
                continue
            path = base / name
            relative = path.relative_to(root).as_posix()
            try:
                if (
                    path.is_symlink()
                    or not path.is_file()
                    or not path.resolve().is_relative_to(root)
                ):
                    continue
                yield relative, path.read_bytes()
            except OSError as error:
                raise Failure("scan_error", "Cannot read source", file=relative) from error


def fingerprint(root, consume=None):
    hashes = {}
    for path, data in sources(root):
        hashes[path] = hashlib.sha256(data).hexdigest()
        if consume:
            consume(path, data, hashes[path])
    encoded = json.dumps(hashes, sort_keys=True).encode("ascii")
    return hashlib.sha256(encoded).hexdigest()
