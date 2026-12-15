"""Exercise actual clients only against a synthetic loopback model endpoint."""

import http.server
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

from syndesmos import hooks, store


class Server(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("content-length", 0)))
        print(
            self.path.split("?")[0],
            len(body),
            b"Syndesmos static evidence" in body,
            b"fixture_buyer" in body,
            flush=True,
        )
        if b"fixture_buyer" in body and b"Syndesmos static evidence" in body:
            self.server.proved = True
        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.end_headers()
        if "responses" in self.path:
            events = [
                dict(type="response.created", response=dict(id="resp_test")),
                dict(
                    type="response.output_item.done",
                    item=dict(
                        id="msg_test",
                        type="message",
                        role="assistant",
                        content=[dict(type="output_text", text="Done")],
                    ),
                ),
                dict(type="response.completed", response=dict(id="resp_test", status="completed")),
            ]
        else:
            events = [
                dict(
                    type="message_start",
                    message=dict(
                        id="msg_fake",
                        type="message",
                        role="assistant",
                        model="claude-sonnet-4-5",
                        content=[],
                        usage=dict(input_tokens=1, output_tokens=0),
                    ),
                ),
                dict(type="content_block_start", index=0, content_block=dict(type="text", text="")),
                dict(
                    type="content_block_delta", index=0, delta=dict(type="text_delta", text="Done")
                ),
                dict(type="content_block_stop", index=0),
                dict(
                    type="message_delta",
                    delta=dict(stop_reason="end_turn", stop_sequence=None),
                    usage=dict(output_tokens=1),
                ),
                dict(type="message_stop"),
            ]
        for evt in events:
            self.wfile.write(
                ("event: " + evt["type"] + "\ndata: " + json.dumps(evt) + "\n\n").encode()
            )


def clients(prefix):
    packages = prefix / "node_modules"
    filename = "codex.exe" if os.name == "nt" else "codex"
    (codex,) = packages.glob("@openai/codex-*/vendor/*/bin/" + filename)
    return {"claude": packages / "@anthropic-ai/claude-code/bin/claude.exe", "codex": codex}


def pin_fixture_commands(binary, env, root, home, db, config):
    # This test simulates a reviewed declaration only in its own temporary home.
    with subprocess.Popen(
        [binary, "app-server"],
        env=env,
        cwd=root,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
    ) as app:
        try:
            for i, (method, params) in enumerate(
                [
                    (
                        "initialize",
                        dict(
                            clientInfo=dict(name="test", version="1"),
                            capabilities=dict(experimentalApi=True),
                        ),
                    ),
                    ("hooks/list", dict(cwds=[str(root)])),
                ]
            ):
                print(
                    json.dumps(dict(id=i + 1, method=method, params=params)),
                    file=app.stdin,
                    flush=True,
                )
                for line in app.stdout:
                    obj = json.loads(line)
                    if obj.get("id") == i + 1:
                        break
            entries = obj["result"]["data"][0]["hooks"]
            if len(entries) != len(hooks.EVENTS):
                raise RuntimeError("Unexpected fixture hooks")
            for h in entries:
                if (
                    h["command"] != hooks.command(db)
                    or Path(h["sourcePath"]).resolve() != home / ".codex/hooks.json"
                    or h["trustStatus"] != "untrusted"
                ):
                    raise RuntimeError("Unexpected hook declaration")
                with config.open("a", encoding="utf8") as out:
                    out.write(
                        "[hooks.state."
                        + json.dumps(h["key"])
                        + "]\ntrusted_hash = "
                        + json.dumps(h["currentHash"])
                        + "\n"
                    )
        finally:
            app.terminate()


def exercise(client, binary):
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp).resolve()
        root = home / "project"
        root.mkdir()
        (root / "sample.py").write_bytes(b"def total(): pass\ndef fixture_buyer(): total()")
        db = home / "map"
        store.run(db, root)
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Server)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = "http://127.0.0.1:" + str(server.server_port)
        server.proved = False
        hooks.configure(db, client, home, True)
        env = dict(
            PATH=os.environ["PATH"],
            HOME=tmp,
            CODEX_HOME=str(home / ".codex"),
            CLAUDE_CONFIG_DIR=str(home / ".claude"),
            CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1",
            ANTHROPIC_BASE_URL=url,
            ANTHROPIC_AUTH_TOKEN="local-test",
            NO_PROXY="127.0.0.1",
            LANG="C.UTF-8",
            SHELL="/bin/bash",
        )
        for key in ("SYSTEMROOT", "COMSPEC", "PATHEXT", "TMP", "TEMP", "PROGRAMFILES", "WINDIR"):
            if key in os.environ:
                env[key] = os.environ[key]
        env["USERPROFILE"] = str(home)
        if os.name == "nt":
            env["SHELL"] = shutil.which("bash") or "bash"
            env["CLAUDE_CODE_GIT_BASH_PATH"] = str(
                Path(os.environ["PROGRAMFILES"]) / "Git/bin/bash.exe"
            )
        if client == "codex":
            config = home / ".codex/config.toml"
            config.write_text(
                f'model_provider = "fixture"\nmodel = "gpt-5"\n[model_providers.fixture]\nname = "test"\nbase_url = "{url}/v1"\nwire_api = "responses"\n[analytics]\nenabled=false\n'
            )
            pin_fixture_commands(binary, env, root, home, db, config)
            args = ["exec", "--skip-git-repo-check", "--ephemeral", "Which callers use total?"]
        else:
            args = [
                "-p",
                "Which callers use total?",
                "--no-session-persistence",
                "--setting-sources",
                "user",
                "--model",
                "sonnet",
            ]
        print(client, flush=True)
        try:
            proc = subprocess.run(
                [binary, *args], env=env, cwd=root, capture_output=True, timeout=60
            )
            if proc.returncode or not server.proved:
                detail = proc.stderr.decode("utf8", "replace").splitlines()
                print(f"::error::{client} exit={proc.returncode} context={server.proved} "
                      f"details={detail[-3:]}")
                print(proc.stderr.decode("utf8", "replace")[-900:])
                raise RuntimeError("Missing evidence")
        finally:
            server.shutdown()
            server.server_close()
            hooks.configure(db, client, home, False)
        if json.loads((home / hooks.SETTINGS[client]).read_text(encoding="utf8")).get("hooks"):
            raise RuntimeError("Uninstall left hooks behind")


if __name__ == "__main__":
    failures = []
    for client, binary in clients(Path(sys.argv[1]).resolve()).items():
        try:
            exercise(client, binary)
        except Exception as error:
            print(f"::error::{client} {type(error).__name__} {str(error)[:180]}")
            failures.append(error)
    if failures:
        raise ExceptionGroup("Client checks failed", failures)
