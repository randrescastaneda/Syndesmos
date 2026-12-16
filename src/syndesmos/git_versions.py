"""Optional local checkout labels. Source fingerprints remain authoritative."""

import json
import os
import re
import subprocess
from pathlib import Path

from .model import identity
from .sources import Failure, executable

UNAVAILABLE = "Git version unavailable"


def repository_root(root):
    # Do not probe unrelated repositories above the user's project tree.
    for folder in (root, *root.parents):
        if folder == folder.parent or folder == Path.home():
            return None
        marker = folder / ".git"
        if marker.is_symlink() or marker.exists():
            return folder


def checkout(root, *, changes):
    folder = repository_root(root)
    if not folder:
        return None
    if (folder / ".git").is_symlink():
        return dict(warning=UNAVAILABLE)
    cwd = Path.cwd()
    excluded = [folder]
    if cwd != cwd.parent and cwd != Path.home():
        excluded.append(repository_root(cwd) or cwd)
    git = executable("git", exclude=excluded)
    if not git:
        return dict(warning=UNAVAILABLE)
    keep = {"SYSTEMROOT", "WINDIR", "HOME", "USERPROFILE", "TMPDIR", "TMP", "TEMP"}
    env = {k: v for k, v in os.environ.items() if k.upper() in keep}
    env.update(
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_NO_LAZY_FETCH="1",
        GIT_ALLOW_PROTOCOL="",
        GIT_TERMINAL_PROMPT="0",
        LC_ALL="C",
    )

    def read(*args):
        return subprocess.check_output(
            [
                git,
                "--no-optional-locks",
                "-c",
                "core.fsmonitor=false",
                "-c",
                "core.hooksPath=" + os.devnull,
                "-c",
                "protocol.allow=never",
                "-C",
                root,
                *args,
            ],
            env=env,
            stdin=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
        )

    try:
        try:
            common, sha, ref = read(
                "rev-parse", "--git-common-dir", "HEAD", "--symbolic-full-name", "HEAD"
            ).splitlines()
            commit = sha.decode("ascii")
            if not re.fullmatch("[0-9a-f]{40}|[0-9a-f]{64}", commit):
                raise ValueError
        except subprocess.CalledProcessError:
            # An initial branch has a name before its first commit.
            common = read("rev-parse", "--git-common-dir").rstrip(b"\n")
            ref = read("symbolic-ref", "HEAD").strip()
            commit = None
        repository = identity(
            os.path.normcase(str((root / os.fsdecode(common)).resolve()))
        )
        ref = ref.decode()
        branch = None if ref == "HEAD" else ref.removeprefix("refs/heads/")
        value = dict(repository=repository, branch=branch, commit=commit)
        if changes:
            # Status can invoke configured clean filters. Never run those.
            keys = (
                read("config", "--includes", "--name-only", "--list", "-z")
                .lower()
                .split(b"\0")
            )
            if any(k.startswith(b"filter.") or k == b"core.worktree" for k in keys):
                value.update(dirty=None, warning="Git change check unavailable")
            else:
                value["dirty"] = bool(
                    read(
                        "status",
                        "--porcelain=v1",
                        "-z",
                        "--ignore-submodules=all",
                        "--untracked-files=normal",
                        "--no-renames",
                        "--",
                        ".",
                    )
                )
        return value
    except (OSError, subprocess.SubprocessError, ValueError, RuntimeError):
        return dict(warning=UNAVAILABLE)


def saved(db):
    if not db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='git_versions'"
    ).fetchone():
        return {}
    result = {}
    for pid, data in db.execute("SELECT member, data FROM git_versions"):
        try:
            item = json.loads(data)
            if item != {"warning": UNAVAILABLE} and not (
                isinstance(item, dict)
                and isinstance(item.get("repository"), str)
                and (item["branch"] is None or isinstance(item["branch"], str))
                and (item["commit"] is None or isinstance(item["commit"], str))
                and (item["dirty"] is None or type(item["dirty"]) is bool)
                and isinstance(item.get("warning", ""), str)
            ):
                raise ValueError
            result[pid] = item
        except (TypeError, KeyError, ValueError):
            result[pid] = dict(
                warning="Invalid saved Git version. Run syndesmos refresh"
            )
    return result


def capture(roots):
    return {root: info for root in roots if (info := checkout(root, changes=True))}


def save(db, roots, before, member_id):
    if before != capture(roots):
        raise Failure("stale", "Git checkout changed during indexing. Retry index")
    versions = {member_id(root): value for root, value in before.items()}
    if versions == saved(db):
        return
    db.execute(
        "CREATE TABLE IF NOT EXISTS git_versions (member TEXT PRIMARY KEY, data TEXT)"
    )
    db.execute("DELETE FROM git_versions")
    db.executemany(
        "INSERT INTO git_versions VALUES (?, ?)",
        [(pid, json.dumps(value)) for pid, value in versions.items()],
    )


def projects(db, *, compare=True):
    recorded = saved(db)
    result = []
    for pid, path in db.execute("SELECT id, root FROM members ORDER BY id"):
        root = Path(path)
        row = dict(id=pid, label=root.name)
        value = recorded.get(pid)
        if value and compare and "commit" in value:
            current = (
                checkout(root, changes=False)
                if root.is_dir() and root.resolve() == root
                else None
            )
            if not current or "commit" not in current:
                value["warning"] = "Current Git version unavailable"
            elif any(current[key] != value[key] for key in current):
                value["warning"] = (
                    "Git version changed since mapping. Run syndesmos refresh"
                )
        if value:
            row["git"] = value
        result.append(row)
    return result


def labels(projects):
    for row in projects:
        if not (version := row.get("git")):
            continue
        fields = [row["label"], "[" + row["id"] + "]", "Git at last refresh"]
        if "commit" in version:
            fields.extend(
                [version["branch"] or "detached", version["commit"] or "no commit"]
            )
            if version["dirty"] is not None:
                fields.append("uncommitted changes" if version["dirty"] else "clean")
        if "warning" in version:
            fields.append(version["warning"])
        yield " ".join(fields)
