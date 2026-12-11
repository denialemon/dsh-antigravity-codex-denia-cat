"""Fast non-blocking hook client for Antigravity -> dedicated Antigravity Yaya desktop pet."""

from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
DAEMON_SCRIPT = SCRIPTS_DIR / "pet_daemon.py"
STATE_DIR = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local")) / "yaya-pet-antigravity"
DAEMON_INFO_FILE = STATE_DIR / "daemon.json"
USER_STATE_FILE = STATE_DIR / "state.json"

USER_CLOSE_COOLDOWN_SECONDS = 600.0


def read_stdin_json() -> dict[str, Any]:
    if sys.stdin is None or sys.stdin.isatty():
        return {}
    try:
        raw = sys.stdin.read()
        if not raw or not raw.strip():
            return {}
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def read_daemon_info() -> tuple[int, str] | None:
    try:
        if not DAEMON_INFO_FILE.is_file():
            return None
        info = json.loads(DAEMON_INFO_FILE.read_text(encoding="utf-8"))
        return int(info["port"]), str(info["token"])
    except Exception:
        return None


def was_recently_closed_by_user() -> bool:
    try:
        if not USER_STATE_FILE.is_file():
            return False
        data = json.loads(USER_STATE_FILE.read_text(encoding="utf-8"))
        closed_at = data.get("closedAt")
        if closed_at is None:
            return False
        return (time.time() - float(closed_at)) < USER_CLOSE_COOLDOWN_SECONDS
    except Exception:
        return False


def send_message(port: int, token: str, body: dict[str, Any], timeout: float = 0.4) -> bool:
    try:
        payload = {"token": token, **body}
        with socket.create_connection(("127.0.0.1", port), timeout=timeout) as sock:
            sock.settimeout(timeout)
            sock.sendall((json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8"))
            resp = sock.recv(256).decode("utf-8", errors="ignore")
            return '"ok": true' in resp or '"ok":true' in resp
    except Exception:
        return False


def spawn_daemon() -> None:
    exe = Path(sys.executable)
    pythonw = exe.with_name("pythonw.exe")
    runner = str(pythonw) if pythonw.is_file() else str(exe)
    flags = 0
    for name in ("DETACHED_PROCESS", "CREATE_NEW_PROCESS_GROUP", "CREATE_NO_WINDOW"):
        flags |= getattr(subprocess, name, 0)
    subprocess.Popen(
        [runner, str(DAEMON_SCRIPT)],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        close_fds=True,
        creationflags=flags,
    )


def ensure_and_send(body: dict[str, Any], allow_spawn: bool) -> bool:
    info = read_daemon_info()
    if info and send_message(info[0], info[1], body):
        return True
    if not allow_spawn:
        return False
    spawn_daemon()
    deadline = time.monotonic() + 1.5
    while time.monotonic() < deadline:
        time.sleep(0.08)
        info = read_daemon_info()
        if info and send_message(info[0], info[1], body, timeout=0.35):
            return True
    return False


def main() -> int:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--event", default="")
    parser.add_argument("--ensure", action="store_true")
    parser.add_argument("--stop", action="store_true")
    args, _ = parser.parse_known_args()

    try:
        if args.stop:
            info = read_daemon_info()
            if info:
                send_message(info[0], info[1], {"action": "shutdown"}, timeout=0.5)
            print("{}", flush=True)
            return 0

        payload = read_stdin_json()
        event = args.event or str(payload.get("hookEventName") or "")

        if args.ensure:
            ensure_and_send({"action": "event", "event": event or "SessionStart", "payload": payload}, allow_spawn=True)
            print("{}", flush=True)
            return 0

        spawn_events = {"SessionStart", "PreInvocation", "PostToolUse"}
        allow_spawn = event in spawn_events and (event == "SessionStart" or not was_recently_closed_by_user())

        ensure_and_send({"action": "event", "event": event, "payload": payload}, allow_spawn=allow_spawn)
    except Exception:
        pass

    print("{}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
