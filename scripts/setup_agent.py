"""Install a private Syndesmos environment from a trusted checkout or local wheel."""

import argparse
import base64
import csv
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from contextlib import ExitStack
from email.parser import BytesParser
from functools import cache
from importlib.metadata import distributions
from pathlib import Path
from zipfile import BadZipFile, ZipFile

ROOT = Path(__file__).resolve().parents[1]
MARKER = "syndesmos-agent-v1"


def invoke(command, hint, timeout=120, cwd=ROOT, env=None):
    try:
        proc = subprocess.run(
            command, capture_output=True, cwd=cwd, timeout=timeout, check=True, env=env
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError(hint) from exc
    return proc.stdout


def isolated(python, env):
    if not python.is_file() or not (env / "pyvenv.cfg").is_file():
        return False
    try:
        cfg = (env / "pyvenv.cfg").read_text(encoding="utf8").lower().splitlines()
    except (UnicodeError, OSError):
        return False
    flags = [
        line.partition("=")[2].strip()
        for line in cfg
        if line.partition("=")[0].strip() == "include-system-site-packages"
    ]
    if flags != ["false"]:
        return False
    try:
        invoke(
            [
                python,
                "-I",
                "-B",
                "-c",
                (
                    "import pip,sys,pathlib; sys.exit(sys.prefix == sys.base_prefix or "
                    "pathlib.Path(sys.prefix).resolve() != pathlib.Path(sys.argv[1]) or "
                    "not pathlib.Path(pip.__file__).resolve().is_relative_to(sys.prefix))"
                ),
                env,
            ],
            "Invalid environment",
            15,
        )
        return True
    except ValueError:
        return False


def installed_package(env):
    folders = [env / "Lib/site-packages", *env.glob("lib/python*/site-packages")]
    return next(distributions(name="syndesmos", path=folders), None)


def verify_wheel(wheel, expected):
    hint = f"Use a trusted Syndesmos wheel matching version {expected}"
    if not wheel.name.startswith(f"syndesmos-{expected}-"):
        raise ValueError(hint)
    try:
        with ZipFile(wheel) as archive:
            entries = [
                name
                for name in archive.namelist()
                if name.endswith(".dist-info/METADATA")
            ]
            if entries != [f"syndesmos-{expected}.dist-info/METADATA"]:
                raise ValueError(hint)
            metadata = BytesParser().parsebytes(
                archive.read(entries[0]), headersonly=True
            )
            if metadata.get_all("Name") != ["syndesmos"] or metadata.get_all(
                "Version"
            ) != [expected]:
                raise ValueError(hint)
    except BadZipFile as exc:
        raise ValueError(hint) from exc


def runtime_version(python, command):
    if not command.is_file() or not os.access(command, os.X_OK):
        return None
    # Verify the command against pip's installation record without running it.
    package = installed_package(command.parent.parent)
    if not package:
        return None
    # A working launcher and demo can hide a missing command module.
    checked = set()
    # Read RECORD itself because Distribution.files can omit missing files.
    for row in csv.reader((package.read_text("RECORD") or "").splitlines()):
        if len(row) != 3:
            return None
        entry = Path(row[0])
        if (
            entry.name == command.name
            and package.locate_file(entry).resolve() == command
        ):
            path = command
        elif entry.parts[:1] == ("syndesmos",) and (
            entry.suffix == ".py" or entry.name == "SKILL.md"
        ):
            path = package.locate_file(entry)
            if path.resolve() != path or not path.is_relative_to(command.parent.parent):
                return None
        else:
            continue
        if not path.is_file():
            return None
        digest = (
            base64.urlsafe_b64encode(hashlib.sha256(path.read_bytes()).digest())
            .rstrip(b"=")
            .decode()
        )
        if row[1] != "sha256=" + digest:
            return None
        checked.add(path.name)
    if not {command.name, "__main__.py", "SKILL.md"} <= checked:
        return None
    try:
        version = (
            invoke(
                [python, "-I", "-B", "-m", "syndesmos", "--version"],
                "Cannot load Syndesmos",
                15,
            )
            .decode()
            .strip()
        )
    except ValueError:
        return None
    return package.version if version == f"syndesmos {package.version}" else None


def sample_project(base):
    # Keep a stable root across ZIP extractions and uninstall/reinstall cycles.
    folder = base / "samples" / "survey"
    source = folder / "survey.py"
    if folder.resolve() != folder or source.is_symlink():
        raise ValueError("Refusing redirected sample path")
    data = (ROOT / "examples/python/survey.py").read_bytes().replace(b"\r\n", b"\n")
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not any(folder.iterdir()):
        with source.open("xb") as stream:
            stream.write(data)
    if (
        set(folder.iterdir()) != {source}
        or not source.is_file()
        or source.read_bytes() != data
    ):
        raise ValueError(f"Preserving unexpected sample contents. Check {folder}")
    return folder


def integrations(python, args):
    request = {
        "uninstall": args.action == "uninstall",
        "reconcile": args.action in ("repair", "upgrade"),
        "client": args.client,
    }
    result = json.loads(
        invoke(
            [python, "-I", "-m", "syndesmos.managed", json.dumps(request)],
            "Client setup failed. Run repair and check the client settings",
        )
    )
    if "error" in result:
        hint = ". Resolve the conflict and repeat the same setup command."
        raise ValueError(
            "Engine installed. Client setup incomplete. "
            + result["error"].rstrip(".")
            + hint
            if not request["uninstall"]
            else result["error"]
        )
    return result["clients"]


REPO = "randrescastaneda/Syndesmos"


@cache
def policy():
    # Load only the trusted installer's sibling, never a module from the project.
    spec = importlib.util.spec_from_file_location(
        "release_policy", ROOT / "src/syndesmos/updates.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def eligible(installed, target):
    """Publisher attests this exact path is maintenance-only. Fail closed."""
    import tomllib

    baseline = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf8"))
    allowed = target.get("tool", {}).get("syndesmos", {}).get("maintenance-from")
    project = target["project"]
    return (
        installed == baseline["project"]["version"]
        and isinstance(allowed, list)
        and installed in allowed
        and policy().patch_release(installed, "v" + project["version"])
        and target.get("build-system") == baseline["build-system"]
        and all(
            project.get(key) == baseline["project"].get(key)
            for key in ("requires-python", "dependencies", "optional-dependencies", "dynamic")
        )
    )


def download(url):
    from urllib.parse import urlsplit
    from urllib.request import urlopen

    with urlopen(url, timeout=45) as response:
        final = urlsplit(response.url)
        if final.scheme != "https" or final.hostname not in {
            "api.github.com",
            "codeload.github.com",
        }:
            raise ValueError("Unexpected release host")
        data = response.read(32_000_001)
        if len(data) > 32_000_000:
            raise ValueError("Release response too large")
        return data


def github(path):
    return json.loads(download(f"https://api.github.com/repos/{REPO}/{path}"))


def resolve_source(selector):
    if selector == "latest":
        selector = policy().stable(github("releases/latest"))
    if selector != "main" and not re.fullmatch(r"v\d+\.\d+\.\d+", selector):
        raise ValueError("Choose latest, an exact vX.Y.Z tag or explicit main")
    ref = "heads/main" if selector == "main" else "tags/" + selector
    obj = github("git/ref/" + ref)["object"]
    if obj["type"] == "tag" and re.fullmatch("[a-f0-9]{40}", obj["sha"]):
        obj = github("git/tags/" + obj["sha"])["object"]
    if obj["type"] != "commit" or not re.fullmatch("[a-f0-9]{40}", obj["sha"]):
        raise ValueError("Cannot establish the official revision")
    return selector, obj["sha"]


def unpack(archive, stage, sha):
    with ZipFile(archive) as z:
        if (
            z.comment != sha.encode()
            or sum(entry.file_size for entry in z.infolist()) > 100_000_000
        ):
            raise ValueError("Release size or commit mismatch")
        for entry in z.infolist():
            parts = entry.filename.rstrip("/").split("/")
            if (
                parts[0] != "Syndesmos-" + sha
                or "\\" in entry.filename
                or ":" in entry.filename
                or any(
                    p in ("", ".", "..")
                    or p.endswith((" ", "."))
                    or re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?", p)
                    for p in parts
                )
                or (entry.external_attr >> 16) & 0o170000 not in (0, 0o100000, 0o040000)
            ):
                raise ValueError("Unsafe release entry")
            if entry.is_dir():
                continue
            target = stage.joinpath(*parts[1:])
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as stream:
                stream.write(z.read(entry))


def skill_files(records, *, recovering=False):
    if not isinstance(records, dict):
        raise TypeError("Invalid managed client record")
    for client, record in records.items():
        if client not in ("codex", "claude") or not isinstance(record, dict):
            raise ValueError("Unexpected client")
        home = Path.home().resolve()
        folder = (
            home / ".agents"
            if client == "codex"
            else Path(os.getenv("CLAUDE_CONFIG_DIR", home / ".claude")).expanduser()
        )
        path = folder / "skills/syndesmos/SKILL.md"
        if (
            path.resolve() != path
            or path.is_symlink()
            or (path.exists() and (not path.is_file() or path.stat().st_nlink != 1))
            or record.get("locations") != [str(path)]
        ):
            raise ValueError("Check original managed skill locations")
        if (
            not recovering
            and path.exists()
            and hashlib.sha256(path.read_bytes()).hexdigest() != record.get("digest")
        ):
            raise ValueError(f"Preserving modified skill at {path}")
        yield client, path


RECEIPTS = ("clients.json", "stata", "source.json")


def discard_backup(backup):
    # Unpublish atomically. Interrupted removal cannot leave a half-empty recovery folder.
    with tempfile.TemporaryDirectory(
        dir=backup.parent, ignore_cleanup_errors=True
    ) as tmp:
        backup.rename(Path(tmp) / "finished")


def preserve(app, records, new_skill):
    backup = app.parent / "agent-rollback"
    skills = list(skill_files(records))
    with tempfile.TemporaryDirectory(dir=app.parent) as tmp:
        pending = Path(tmp) / "pending"
        pending.mkdir(mode=0o700)
        for name in ("owner", *RECEIPTS):
            if (app / name).is_file():
                shutil.copyfile(app / name, pending / name)
        for client, path in skills:
            if path.is_file():
                shutil.copyfile(path, pending / client)
        (pending / "new-skill").write_bytes(new_skill)
        if backup.exists() or backup.is_symlink():
            raise ValueError("Check the previous update before continuing")
        pending.rename(backup)
    try:
        (app / "venv").rename(backup / "venv")
    except BaseException:
        if not (backup / "venv").exists():
            discard_backup(backup)
        raise


def restore(app):
    backup = app.parent / "agent-rollback"
    if backup.resolve() != backup or not backup.is_dir():
        raise ValueError("Check rollback folder")
    allowed = {
        "owner",
        *RECEIPTS,
        "new-skill",
        "codex",
        "claude",
        "venv",
        "failed",
        "restoring",
    }
    for entry in backup.iterdir():
        directory = entry.name in ("venv", "failed")
        if (
            entry.name not in allowed
            or entry.resolve() != entry
            or entry.is_symlink()
            or (
                not entry.is_dir()
                if directory
                else not entry.is_file() or entry.stat().st_nlink != 1
            )
        ):
            raise ValueError("Unexpected or redirected backup entry")
    if (backup / "owner").read_text(encoding="utf8") != MARKER:
        raise ValueError("Check rollback folder")
    old = backup / "venv"
    current = app / "venv"
    restoring = backup / "restoring"
    if old.exists():
        # Restore the engine even if the original client location needs attention.
        restoring.touch()
        if current.exists():
            current.rename(backup / "failed")
        old.rename(current)
    elif not current.is_dir():
        raise ValueError("Previous environment unavailable")
    elif not restoring.exists():
        # Interrupted after staging but before moving the previous engine.
        discard_backup(backup)
        return
    records = json.loads((backup / "clients.json").read_bytes())
    skills = list(skill_files(records, recovering=True))
    new_skill = (backup / "new-skill").read_bytes()
    for client, path in skills:
        saved = backup / client
        if saved.exists() and hashlib.sha256(saved.read_bytes()).hexdigest() != records[
            client
        ].get("digest"):
            raise ValueError("Saved skill does not match the installation record")
    for client, path in skills:
        if path.is_file() and path.read_bytes() == new_skill:
            if (backup / client).exists():
                path.write_bytes((backup / client).read_bytes())
            else:
                path.unlink()
    for name in RECEIPTS:
        if (backup / name).is_file():
            shutil.copyfile(backup / name, app / name)
        else:
            (app / name).unlink(missing_ok=True)
    discard_backup(backup)


def read_provenance(path):
    if not path.is_file():
        return {}
    try:
        record = json.loads(path.read_bytes())
    except (ValueError, RecursionError):
        return {}
    if (
        not isinstance(record, dict)
        or record.get("repository") != REPO
        or not isinstance(record.get("commit"), str)
        or not re.fullmatch("[a-f0-9]{40}", record["commit"])
    ):
        return {}
    # Retain usable identity for replacement checks even if repair is required.
    version = record.get("version")
    if not isinstance(version, str) or not re.fullmatch(r"\d+\.\d+\.\d+", version):
        record.pop("version", None)
    if record.get("selector") not in ("main", "v" + record.get("version", "")):
        record.pop("selector", None)
    if not isinstance(record.get("requirements"), list) or not all(
        isinstance(item, str) for item in record["requirements"]
    ):
        record.pop("requirements", None)
    return record


def verify_install(python, report):
    cli = [python, "-I", "-m", "syndesmos"]
    hint = "Installed dependency or client verification failed"
    invoke([python, "-I", "-m", "pip", "--isolated", "check"], hint)
    with tempfile.TemporaryDirectory() as tmp:
        demo = json.loads(invoke([*cli, "demo", "--json"], hint, cwd=tmp))
        doctor = json.loads(
            invoke(
                [*cli, "doctor", "--json"],
                hint,
                cwd=tmp,
                env=dict(os.environ, HOME=tmp, USERPROFILE=tmp),
            )
        )
        if [c["caller"] for c in demo["callers"]] != ["report", "baseline"] or doctor[
            "status"
        ] != "ok":
            raise ValueError(hint)
        for client in report["managed_clients"]:
            state = json.loads(
                invoke(
                    [*cli, "skill", "status", "--client", client, "--json"],
                    hint,
                    cwd=tmp,
                )
            )
            if state["skills"][client]["state"] != "installed":
                raise ValueError(hint)
    if report["stata_requested"]:
        pins = report.get("requirements", report["provenance"].get("requirements", []))
        if not pins:
            raise ValueError(hint)
        for requirement in pins:
            name, _, revision = requirement.partition(" @ git+")
            commit = revision.rpartition("@")[2]
            if not re.fullmatch("[a-f0-9]{40}", commit):
                raise ValueError("Unsupported dependency pin")
            code = """import importlib.metadata as md,json,sys
d=md.distribution(sys.argv[1])
print(json.dumps([d.version,json.loads(d.read_text("direct_url.json"))["vcs_info"]["commit_id"]]))"""
            version, actual = json.loads(invoke([python, "-I", "-c", code, name], hint))
            option = {"stata-registry": "stata", "do2screen-py": "lineage"}.get(name)
            if actual != commit or doctor["optional"].get(option) != version:
                raise ValueError(hint)
    return doctor["optional"]


def update(args, app, records, report, python):
    import tomllib

    if not (app / "venv").is_dir():
        raise ValueError(
            "A managed installation is required. Keep standalone upgrades in the original environment"
        )
    skills = list(skill_files(records))
    automatic = getattr(args, "action", None) == "automatic"
    if automatic:
        # Discovery may be hours old. A tag alone can outlive a withdrawn release.
        if policy().stable(github("releases/tags/" + args.source)) != args.source:
            raise ValueError("Published release changed. Check again")
    selector, sha = resolve_source("latest" if args.source is None else args.source)
    if args.apply and args.apply != sha:
        raise ValueError("The source changed. Preview again")
    base = app.parent
    report.update(
        selected=selector,
        commit=sha,
        changed=False,
        maps=sorted(
            str(path)
            for pattern in ("*.sqlite", "workspaces/map-*.sqlite")
            for path in base.glob(pattern)
        ),
        skills=[str(path) for _, path in skills],
    )
    previous = report["provenance"]
    report["previous"] = {
        "selector": previous.get("selector"),
        "commit": previous.get("commit"),
        "version": report["version"] or previous.get("version"),
    }
    if (
        report["installed"]
        and "requirements" in previous
        and "selector" in previous
        and previous.get("commit") == sha
        and previous.get("version") == report["version"]
    ):
        try:
            report["optional"] = verify_install(python, report)
            report["plan"] = "Already current"
            report["target_version"] = report["version"]
            return report
        except ValueError:
            pass
    with tempfile.TemporaryDirectory(dir=base) as tmp:
        archive = Path(tmp) / "source.zip"
        source = Path(tmp) / "source"
        archive.write_bytes(download(f"https://codeload.github.com/{REPO}/zip/{sha}"))
        unpack(archive, source, sha)
        metadata = tomllib.loads((source / "pyproject.toml").read_text(encoding="utf8"))
        project = metadata["project"]
        version = project["version"]
        if project["name"] != "syndesmos" or (
            selector != "main" and selector != "v" + version
        ):
            raise ValueError("Release metadata mismatch")
        installed = installed_package(app / "venv")
        current = installed.version if installed else report["previous"]["version"]
        report["previous"]["version"] = current
        report["target_version"] = version
        if current and tuple(map(int, version.split("."))) < tuple(
            map(int, current.split("."))
        ):
            raise ValueError("Downgrade requires manual rollback")
        # A preview SHA pins the download. It does not authorize a source switch.
        launcher = "py -3" if os.name == "nt" else "python3"
        command = f"{launcher} -I scripts/setup_agent.py update"
        if (
            args.source in (None, "latest")
            and previous.get("commit")
            and previous["commit"] != sha
            and version == report["previous"]["version"]
        ):
            return dict(
                report,
                status="blocked",
                plan="Blocked: stable would replace a different build of the same version.",
                next=f"To switch intentionally, preview {command} --source {selector}. "
                f"Check the commit, then run {command} --source {selector} --apply {sha}",
            )
        new_skill = (source / "src/syndesmos/SKILL.md").read_bytes()
        installer = source / "scripts/setup_agent.py"
        if not installer.is_file():
            raise ValueError("Missing installer")
        if report["stata_requested"] and not report["tools"]["git"]:
            raise ValueError("Git is required for the selected Stata extras")
        report.update(
            plan="Replace managed environment and reconcile managed skills",
            next=f"{command} --source {selector} --apply {sha}"
            if args.source == selector
            else f"{command} --apply {sha}",
            requirements=project.get("optional-dependencies", {}).get("stata", [])
            if report["stata_requested"]
            else [],
        )
        if automatic:
            if (not report["installed"] or previous.get("selector") == "main"
                    or current != report["version"] or not eligible(current, metadata)):
                return dict(report, status="blocked", plan="Confirmation required",
                            next="Review release changes and preview a manual update.")
            args.apply = sha
        if not args.apply:
            return report
        preserve(app, records, new_skill)
        try:
            result = json.loads(
                invoke(
                    [sys.executable, "-I", installer, "upgrade", "--json"],
                    "Upgrade failed. Check build tools and selected requirements",
                    900,
                    cwd=source,
                )
            )
            if (
                result["version"] != version
                or runtime_version(python, Path(report["executable"])) != version
            ):
                raise ValueError("Upgrade version mismatch")
            optional = verify_install(python, report)
            provenance = {
                "commit": sha,
                "selector": selector,
                "version": version,
                "repository": REPO,
                "requirements": report["requirements"],
            }
            (app / "source.json").write_text(json.dumps(provenance), encoding="utf8")
            report.update(
                provenance=provenance,
                version=version,
                changed=True,
                installed=True,
                optional=optional,
                demo="passed",
                next="Restart clients. Check affected maps and refresh only when authorized.",
            )
        except BaseException:
            restore(app)
            raise
        discard_backup(base / "agent-rollback")
        return report


def staged_upgrade(args, base):
    # Also recognize the staging layout used by the v0.3.0 and v0.3.1 installers.
    return (
        args.action == "upgrade"
        and ROOT.parent.parent == base
        and ROOT.parent.name.startswith("tmp")
        and ROOT.name == "source"
        and (base / "agent-rollback/venv").is_dir()
        and not (base / "agent/venv").exists()
    )


def setup(args):
    if sys.version_info < (3, 11):  # noqa: UP036 - standalone pre-install check
        raise ValueError("Use Python 3.11 or later")
    try:
        import ensurepip
        import sqlite3
        import venv
    except ImportError as exc:
        raise ValueError(
            "Install Python with SQLite, venv and ensurepip support"
        ) from exc

    base = Path.home().resolve() / ".syndesmos"
    app = base / "agent"
    marker = app / "owner"
    receipt = app / "clients.json"
    extra = app / "stata"
    env = app / "venv"
    windows = os.name == "nt"
    bin_dir = env / ("Scripts" if windows else "bin")
    python = bin_dir / ("python.exe" if windows else "python")
    command = bin_dir / ("syndesmos.exe" if windows else "syndesmos")
    for path in (
        app,
        marker,
        app / "source.json",
        env,
        bin_dir,
        env / "pyvenv.cfg",
        receipt,
        command,
        extra,
    ):
        if (
            path.is_symlink()
            or path.resolve() != path
            or (path.name in RECEIPTS and path.is_file() and path.stat().st_nlink != 1)
        ):
            raise ValueError(f"Refusing redirected installation path {path}")
    if app.exists() and (
        not marker.is_file() or marker.read_text(encoding="utf8") != MARKER
    ):
        raise ValueError("Refusing to change an unmanaged installation directory")
    if args.action == "recover":
        if not app.exists():
            raise ValueError("No managed installation")
        restore(app)
        args.action = "check"
    # Only the verified staged child is allowed to populate an empty environment during update.
    staged = staged_upgrade(args, base)
    if (base / "agent-rollback").exists() and args.action != "check" and not staged:
        raise ValueError(
            "Interrupted update. Inspect the rollback folder and use recover first"
        )
    if app.exists() and not receipt.is_file():
        raise ValueError(
            f"Restore the missing installation record {receipt} before continuing"
        )
    tools = {name: shutil.which(name) for name in ("git", "Rscript", "codex", "claude")}
    healthy = isolated(python, env)
    version = runtime_version(python, command) if healthy else None
    if extra.exists() and (not extra.is_file() or extra.read_bytes() != b"stata"):
        raise ValueError(f"Review unexpected file at {extra}")
    report = {
        "status": "ok",
        "python": sys.version.split()[0],
        "sqlite": sqlite3.sqlite_version,
        "ensurepip": ensurepip.version(),
        "venv": venv.__name__,
        "tools": tools,
        "executable": str(command),
        "stata_requested": extra.exists(),
        "installed": bool(version),
        "version": version,
    }
    records = json.loads(receipt.read_bytes()) if receipt.exists() else {}
    if not isinstance(records, dict) or any(
        key not in ("codex", "claude") or not isinstance(record, dict)
        for key, record in records.items()
    ):
        raise ValueError(f"Check the installation record {receipt}")
    legacy = {key: r["maps"] for key, r in records.items() if r.get("maps")}
    report.update(managed_clients=sorted(records), legacy_connections=legacy)
    provenance = app / "source.json"
    report["provenance"] = read_provenance(provenance)
    report["recovery_available"] = (base / "agent-rollback").is_dir()
    if args.action == "check":
        return report
    if legacy:
        raise ValueError(
            "With the old executable run disconnect --workspace NAME --client CLIENT "
            "for each legacy connection listed by check. See docs/MIGRATION.md"
        )
    if args.action == "automatic":
        if not version:
            raise ValueError("Automatic updates require a healthy managed installation")
        args.source = policy().claim(version)
        if not args.source:
            raise ValueError("No authorized maintenance update pending")
    if args.action in ("update", "automatic"):
        return update(args, app, records, report, python)
    if args.action == "uninstall":
        if app.exists() and set(app.iterdir()) - {
            marker,
            receipt,
            env,
            extra,
            provenance,
        }:
            raise ValueError(f"Review extra files in {app} before removal")
        if records:
            if not healthy:
                raise ValueError("Run repair first to restore client management")
            integrations(python, args)
        if env.exists():
            shutil.rmtree(env)
        if app.exists():
            provenance.unlink(missing_ok=True)
            receipt.unlink(missing_ok=True)
            extra.unlink(missing_ok=True)
            if set(app.iterdir()) != {marker}:
                raise ValueError(f"Review extra files left in {app}")
            marker.unlink()
            app.rmdir()
            if policy().local("updates.json").exists():
                policy().save({"mode": "off"})
        report.update(
            installed=False,
            version=None,
            managed_clients=[],
            retained=str(base),
            provenance={},
        )
        return report
    import tomllib

    expected = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf8"))[
        "project"
    ]["version"]
    installed = installed_package(env)
    if installed and installed.version != expected:
        if args.action != "upgrade":
            raise ValueError(
                "Review docs/MIGRATION.md and use upgrade to change version"
            )
        if tuple(map(int, installed.version.split("."))) > tuple(
            map(int, expected.split("."))
        ):
            raise ValueError(
                "Use a matching or newer installer. See docs/MIGRATION.md for rollback"
            )
    stata = args.stata or extra.exists()
    if args.wheel:
        wheel = args.wheel.expanduser().resolve()
        if not wheel.is_file() or not wheel.match("syndesmos-*.whl") or stata:
            raise ValueError(
                "Use a trusted core wheel only for installations without Stata"
            )
    if stata and not tools["git"]:
        raise ValueError("Install Git for Stata support or omit --stata")
    if args.sample:
        args.project = [sample_project(base)]
    if not app.exists():
        base.mkdir(mode=0o700, exist_ok=True)
        app.mkdir(mode=0o700)
        marker.write_text(MARKER, encoding="utf8")
        receipt.write_bytes(b"{}")
    if not healthy:
        if env.exists():
            shutil.rmtree(env)
        invoke(
            [sys.executable, "-I", "-m", "venv", env],
            "Install Python with venv and ensurepip support",
        )
        if not isolated(python, env):
            raise ValueError("Unable to verify the isolated Python and pip paths")
    if (
        args.action in ("upgrade", "repair")
        or not report["installed"]
        or args.stata
        or args.wheel
    ):
        provenance.unlink(missing_ok=True)
        report["provenance"] = {}
        source = (
            ["--no-index", "--no-deps", wheel]
            if args.wheel
            else [".[stata]" if stata else "."]
        )
        invoke(
            [
                python,
                "-I",
                "-m",
                "pip",
                "--isolated",
                "install",
                "--disable-pip-version-check",
                "--force-reinstall",
                *source,
            ],
            "Installation failed. Check build tools and network access, or supply --wheel for offline core setup",
            600,
        )
    cli = [python, "-I", "-m", "syndesmos"]
    hint = "Verification failed. Try repair from a trusted checkout"
    with tempfile.TemporaryDirectory() as tmp:
        demo = json.loads(invoke([*cli, "demo", "--json"], hint, cwd=tmp))
        # Verify tools independently of any damaged or locked user maps.
        check_env = dict(os.environ, HOME=tmp, USERPROFILE=tmp)
        doctor = json.loads(
            invoke([*cli, "doctor", "--json"], hint, cwd=tmp, env=check_env)
        )
    version = runtime_version(python, command)
    if version != expected or [row["caller"] for row in demo.get("callers", [])] != [
        "report",
        "baseline",
    ]:
        raise ValueError(hint)
    if stata:
        if doctor["optional"]["lineage"] != "1.1.0":
            raise ValueError(
                "Run repair --stata to restore the pinned Stata dependencies"
            )
        extra.write_bytes(b"stata")
        report["stata_requested"] = True
    report.update(
        installed=True, version=version, demo="passed", optional=doctor["optional"]
    )
    if args.action == "install":
        report["update_choice"] = (
            "Keep existing preferences (default Off), or choose updates notify "
            "(recommended). Automatic requires explicit standing permission."
        )
    if args.project:
        paths = [path.expanduser().resolve() for path in args.project]
        data = json.loads(
            invoke(
                [*cli, "register", args.workspace, *paths, "--json"],
                (
                    "Cannot register the sample. If this name is already in use, repeat setup with --sample --workspace NEW_NAME."
                    if args.sample
                    else "Check the workspace name, project paths and syntax. Try register separately for details"
                ),
                600,
            )
        )
        report.update(workspace=args.workspace, counts=data["counts"])
    if args.client or (args.action in ("upgrade", "repair") and records):
        report["clients"] = integrations(python, args)
        report["managed_clients"] = sorted(json.loads(receipt.read_bytes()))
        report["next"] = "Restart the client to load the skill."
    return report


def display(report):
    sys.stdout.reconfigure(errors="backslashreplace")
    if "error" in report:
        print("Setup stopped.", report["error"])
        return
    if "update_choice" in report:
        print(report["update_choice"])
    if "plan" in report:
        previous = report["previous"]
        print(
            "Installed before update",
            previous["selector"] or "unknown",
            previous["version"],
            previous["commit"] or "unknown",
        )
        print(
            "Selected", report["selected"], report["target_version"], report["commit"]
        )
        print(report["plan"])
        if report["status"] == "blocked":
            print(report["next"])
            return
        print(
            "Managed skills",
            report["skills"],
            "requirements",
            report.get("requirements", []),
        )
        print("Check these maps after updating", report["maps"])
        if report.get("next"):
            print(report["next"])
        return
    if "retained" in report:
        print(
            "Managed installation removed. Workspace data retained in",
            report["retained"],
        )
        return
    launcher = "py -3" if os.name == "nt" else "python3"
    print(f"Python {report['python']} with SQLite {report['sqlite']}")
    if "demo" not in report:
        print("Optional tools on PATH")
        for name, path in report["tools"].items():
            print(" ", name, "-", path or "not found")
        print("Managed clients", ", ".join(report["managed_clients"]) or "none")
        if report["legacy_connections"]:
            print(
                "Disconnect before upgrading. See docs/MIGRATION.md",
                report["legacy_connections"],
            )
        if not report["installed"]:
            print(f"Ready to install. Run {launcher} -I scripts/setup_agent.py install")
            return
    print("Syndesmos", report["version"], "executable", report["executable"])
    if "demo" in report:
        print("Demo passed. Found report and baseline calling total.")
        optional = report["optional"]
        if optional["r"].startswith("Install"):
            print("For R support install R with Rscript on PATH.")
        if not report["stata_requested"]:
            print(
                f"For Stata support run {launcher} -I scripts/setup_agent.py install --stata"
            )
    if "workspace" in report:
        print(
            f"Registered {report['workspace']} with {report['counts']['files']} files."
        )
    for target, path in report.get("clients", {}).items():
        print(target, "skill checked at", path)
    if report.get("next"):
        print(report["next"])


class Parser(argparse.ArgumentParser):
    def error(self, message):
        if "--json" in sys.argv:
            print(
                json.dumps(
                    {"status": "usage", "error": "Check setup arguments with --help"}
                )
            )
            self.exit(2)
        super().error(message)


def make_parser():
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument(
        "action",
        choices=(
            "check",
            "install",
            "upgrade",
            "repair",
            "uninstall",
            "update",
            "recover",
            "automatic",
        ),
    )
    parser.add_argument(
        "--client",
        choices=("codex", "claude", "both"),
        help="Manage the portable skill for the selected client",
    )
    parser.add_argument("--workspace", help="Name a new or registered workspace")
    projects = parser.add_mutually_exclusive_group()
    projects.add_argument(
        "--sample",
        action="store_true",
        help="Register the bundled example in a stable survey workspace",
    )
    projects.add_argument(
        "--project",
        action="append",
        type=Path,
        help="Project to register. Repeat for siblings",
    )
    parser.add_argument("--wheel", type=Path, help="Offline core wheel")
    parser.add_argument(
        "--stata", action="store_true", help="Install the pinned Stata analyzers"
    )
    parser.add_argument(
        "--source",
        help="Latest stable avoids same-version replacements. "
        "Choose vX.Y.Z or main explicitly to switch at the same version.",
    )
    parser.add_argument(
        "--apply",
        metavar="SHA",
        help="Apply a previewed update only at this exact commit",
    )
    parser.add_argument("--json", action="store_true")
    return parser


def main():
    args = make_parser().parse_args()
    try:
        if args.sample and args.workspace is None:
            args.workspace = "survey"
        if args.workspace is not None and not re.fullmatch(
            "[a-z][a-z0-9_-]{0,39}", args.workspace
        ):
            raise ValueError(
                "Use a workspace name starting with a lowercase letter and up to 40 letters, digits, _ or -"
            )
        if args.action != "update" and (args.source or args.apply):
            raise ValueError("--source and --apply require update")
        if args.action in ("check", "uninstall", "update", "recover", "automatic") and any(
            (args.client, args.workspace, args.project, args.wheel, args.stata)
        ):
            raise ValueError("Use setup options with install, upgrade or repair")
        if args.project and not args.workspace:
            raise ValueError("Provide --workspace NAME with --project")
        if args.workspace and not (args.project or args.sample):
            raise ValueError("Choose --sample or --project for this workspace")
        if args.wheel:
            import tomllib

            metadata = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf8"))
            verify_wheel(args.wheel.expanduser().resolve(), metadata["project"]["version"])
        with ExitStack() as stack:
            base = Path.home().resolve() / ".syndesmos"
            # A verified upgrade runs in a separate process while its parent
            # owns the maintenance lock. Recovery must also exclude an orphan.
            child = staged_upgrade(args, base)
            if child or args.action == "recover":
                stack.enter_context(policy().lock("staged.lock"))
                if child and not staged_upgrade(args, base):
                    raise ValueError("Staged upgrade interrupted. Check recovery")
            if not child and args.action != "check":
                stack.enter_context(policy().lock())
            result = setup(args)
    except (
        OSError,
        ValueError,
        RuntimeError,
        IndexError,
        BadZipFile,
        AttributeError,
        KeyError,
        TypeError,
    ) as exc:
        result = {"status": "error", "error": str(exc)}
    if args.json:
        print(json.dumps(result))
    else:
        display(result)
    return int(result["status"] != "ok")


if __name__ == "__main__":
    raise SystemExit(main())
