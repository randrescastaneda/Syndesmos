"""Shared local release policy. Also loaded by the standalone trusted installer."""

import json
import os
import re
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

DAY = 86400
MODES = ("off", "notify", "automatic")
ACTIONS = (*MODES, "status", "check", "poll", "postpone", "dismiss")
URL = "https://api.github.com/repos/randrescastaneda/Syndesmos/releases/latest"


def numbers(tag):
    if not isinstance(tag, str) or not re.fullmatch(
        r"v(?:0|[1-9][0-9]{0,8})(?:\.(?:0|[1-9][0-9]{0,8})){2}", tag
    ):
        raise ValueError("Expected a stable vX.Y.Z release")
    return tuple(map(int, tag[1:].split(".")))


def stable(data):
    if (
        not isinstance(data, dict)
        or data.get("draft") is not False
        or data.get("prerelease") is not False
        or not isinstance(data.get("published_at"), str)
        or not data["published_at"]
    ):
        raise ValueError("Expected a published stable release")
    numbers(data.get("tag_name"))
    return data["tag_name"]


def fetch():
    from urllib.request import HTTPRedirectHandler, build_opener, ProxyHandler, Request

    class NoRedirect(HTTPRedirectHandler):
        def redirect_request(self, *args):
            return None

    request = Request(URL, headers={"User-Agent": "Syndesmos"})
    with build_opener(ProxyHandler({}), NoRedirect()).open(
        request, timeout=2
    ) as response:
        raw = response.read(262145)
        if response.status != 200 or len(raw) > 262144:
            raise ValueError("Invalid release response")
        return stable(json.loads(raw))


def latest():
    # Bound even DNS and slow responses. This child only reads a fixed public URL.
    result = subprocess.run(
        [sys.executable, "-I", "-B", __file__],
        timeout=3,
        capture_output=True,
        check=True,
    )
    tag = result.stdout.decode("ascii").strip()
    numbers(tag)
    return tag


def local(name):
    path = Path.home().resolve() / ".syndesmos" / name
    if (
        path.is_symlink()
        or path.resolve() != path
        or (path.exists() and (not path.is_file() or path.stat().st_nlink != 1))
    ):
        raise ValueError("Check local update files")
    return path


class Busy(ValueError):
    pass


@contextmanager
def lock(name="maintenance.lock"):
    """Exclusive nonblocking writer lock. Closing or terminating releases it."""
    path = local(name)
    path.parent.mkdir(exist_ok=True, mode=0o700)
    with path.open("a+b") as handle:
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise Busy("Maintenance busy. Retry when the other agent finishes") from exc
        yield


def read():
    path = local("updates.json")
    if not path.exists():
        return {"mode": "off"}
    data = json.loads(path.read_bytes())
    if not isinstance(data, dict) or data.get("mode") not in MODES:
        raise ValueError("Check update preferences")
    for field in ("last_check", "resume", "pending_since"):
        if type(data.get(field, 0)) is not int:
            raise ValueError("Invalid update time")
    for field in ("release", "pending", "seen", "dismissed", "later", "attempted"):
        if field in data:
            numbers(data[field])
    if ("later" in data) != ("resume" in data):
        raise ValueError("Invalid postponement")
    return data


def due():
    # Discovery is always local and never depends on healthy update settings.
    try:
        data = read()
        return data["mode"] != "off" and (
            "last_check" not in data or int(time.time()) - data["last_check"] >= DAY
        )
    except (ValueError, RuntimeError, OSError):
        return False


def save(data):
    path = local("updates.json")
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        staged = Path(tmp) / "state"
        staged.write_text(json.dumps(data, sort_keys=True), encoding="utf8")
        staged.replace(path)


def patch_release(installed, tag):
    old, new = numbers("v" + installed), numbers(tag)
    return old[:2] == new[:2] and new > old


def claim(installed):
    # The external installer holds lock() through verification and replacement.
    data = read()
    tag = data.pop("pending", None)
    if not tag:
        return None
    started = data.pop("pending_since", 0)
    if (
        data["mode"] == "automatic"
        and tag == data.get("release")
        and tag not in (data.get("attempted"), data.get("dismissed"), data.get("later"))
        and 0 <= int(time.time()) - started < DAY
        and patch_release(installed, tag)
    ):
        data["attempted"] = tag
        save(data)
        return tag
    save(data)


def manage(action, installed):
    now = int(time.time())
    data = read()
    result = dict(
        status="ok", installed=installed, checked=False, notify=False, automatic=False
    )

    def report(outcome):
        tag = data.get("release")
        available = bool(tag and numbers(tag) > numbers("v" + installed))
        message = f"Installed {installed}. Updates {data['mode']}. {outcome}."
        if tag and (action in ("status", "check") or result["notify"]):
            message += f" Last known stable {tag}."
            if available:
                message += " Update available."
        if (
            action == "poll"
            and not result["notify"]
            and outcome == "newer stable release"
        ):
            message = "Release check complete."
        if result["automatic"]:
            message += " Run automatic with the matching trusted installer."
        return dict(
            result,
            mode=data["mode"],
            last_check=data.get("last_check"),
            release=tag,
            available=available,
            outcome=outcome,
            dismissed=data.get("dismissed"),
            postponed=data.get("later"),
            resume=data.get("resume"),
            messages=[message],
        )

    def skip():
        if data["mode"] == "off":
            return "disabled"
        if "last_check" in data and now - data["last_check"] < DAY:
            return "not due"

    if action == "status":
        return report("local preferences")
    if action == "poll" and skip():
        return report(skip())
    try:
        with lock():
            data = read()
            if action == "poll" and skip():
                return report(skip())
            if action in ("off", "notify", "postpone", "dismiss"):
                data.pop("pending", None)
                data.pop("pending_since", None)
            if action in MODES:
                data["mode"] = action
                save(data)
                return report("preference saved")
            if action in ("postpone", "dismiss"):
                tag = data.get("release")
                if not tag or numbers(tag) <= numbers("v" + installed):
                    raise ValueError("Check for a newer release first")
                for field in ("seen", "dismissed", "later", "resume"):
                    data.pop(field, None)
                if action == "postpone":
                    data.update(later=tag, resume=now + DAY)
                else:
                    data.update(dismissed=tag)
                save(data)
                return report(
                    "postponed one day" if action == "postpone" else "dismissed"
                )
            if action not in ("poll", "check"):
                raise ValueError("Unknown update request")
            # Reserve the attempt before any network activity, even if interrupted.
            data["last_check"] = now
            save(data)
            result["checked"] = True
            try:
                tag = latest()
            except (ValueError, OSError, subprocess.SubprocessError):
                return report("unavailable")
            if data.get("pending") != tag:
                data.pop("pending", None)
                data.pop("pending_since", None)
            data["release"] = tag
            newer = numbers(tag) > numbers("v" + installed)
            if tag == data.get("later") and now >= data["resume"]:
                del data["later"], data["resume"]
            if newer and tag not in (data.get("dismissed"), data.get("later")):
                if data.get("seen") != tag:
                    data["seen"] = tag
                    result["notify"] = action == "poll"
                if (
                    action == "poll"
                    and data["mode"] == "automatic"
                    and data.get("attempted") != tag
                    and patch_release(installed, tag)
                ):
                    data.update(pending=tag, pending_since=now)
                    result["automatic"] = True
            save(data)
            return report(
                "newer stable release" if newer else "no newer stable release"
            )
    except Busy:
        if action == "poll":
            return report("busy")
        raise


if __name__ == "__main__":
    print(fetch())
