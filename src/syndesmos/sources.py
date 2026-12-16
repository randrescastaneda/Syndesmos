"""Inventory selected sources without following links or reading excluded files."""

import hashlib
import json
import os
import re
import shutil
import stat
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


def executable(name, *, exclude=None):
    # An unqualified Windows lookup can search the current project first.
    filename = name + ".exe" if os.name == "nt" else name
    for directory in os.get_exec_path():
        path = Path(directory)
        if not path.is_absolute():
            continue
        found = shutil.which(str(path / filename))
        if found and exclude is not None:
            resolved = Path(found).resolve()
            if (
                resolved.is_relative_to(exclude)
                or Path(found).is_relative_to(exclude)
                or path.resolve() == Path.cwd()
                or resolved.parent == Path.cwd()
            ):
                continue
        if found:
            return found
    return None


def validate(root: Path, database: Path):
    if root == root.parent or Path.home().resolve().is_relative_to(root):
        raise Failure(
            "invalid_path", "Select a project below the filesystem or home root"
        )
    if database.is_relative_to(root):
        raise Failure("invalid_path", "Choose a database outside the project")
    if not root.is_dir() or root.resolve() != root:
        raise Failure("invalid_path", "Project directory missing or redirected")
    if (root / "pyvenv.cfg").exists():
        raise Failure(
            "invalid_path", "Select a project outside the virtual environment"
        )


def allowed(name):
    return not name.startswith(".") and not PRIVATE.search(name)


def scan_error(error):
    raise Failure("scan_error", "Cannot enumerate project directories") from error


DIRECTORY_READS = (
    hasattr(os, "fwalk") and hasattr(os, "O_NOFOLLOW") and os.open in os.supports_dir_fd
)


def sources(root):
    walk = os.fwalk if DIRECTORY_READS else os.walk
    for directory, dirs, files, *handles in walk(root, onerror=scan_error):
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
                if handles:
                    # Read relative to the directory already verified by fwalk.
                    # Refuse links even if a file is replaced after enumeration.
                    handle = handles[0]
                    if not stat.S_ISREG(
                        os.stat(name, dir_fd=handle, follow_symlinks=False).st_mode
                    ):
                        continue
                    fd = os.open(
                        name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=handle
                    )
                    with os.fdopen(fd, "rb") as stream:
                        if not stat.S_ISREG(os.fstat(fd).st_mode):
                            continue
                        data = stream.read()
                    yield relative, data
                    continue
                if (
                    path.is_symlink()
                    or not path.is_file()
                    or not path.resolve().is_relative_to(root)
                ):
                    continue
                yield relative, path.read_bytes()
            except OSError as error:
                raise Failure(
                    "scan_error", "Cannot read source", file=relative
                ) from error


def fingerprint(root, consume=None):
    hashes = {}
    for path, data in sources(root):
        hashes[path] = hashlib.sha256(data).hexdigest()
        if consume:
            consume(path, data, hashes[path])
    encoded = json.dumps(hashes, sort_keys=True).encode("ascii")
    return hashlib.sha256(encoded).hexdigest()
