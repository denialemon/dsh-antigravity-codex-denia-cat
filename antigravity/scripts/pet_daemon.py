"""Dedicated Antigravity-only daemon for Yaya desktop pet."""

from __future__ import annotations

import json
import os
import secrets
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

PROTOCOL_VERSION = 1
HOST_NAME = "Antigravity"
USAGE_LABEL = "Antigravity 用量"
DEFAULT_X_OFFSET = 0
CONTEXT_WINDOW_TOKENS = 1_000_000

SCRIPTS_DIR = Path(__file__).resolve().parent
HELPER_SCRIPT = SCRIPTS_DIR / "pet_helper.py"
LOCAL_CONFIG_FILE = SCRIPTS_DIR.parent / "pet_config.json"
AGY_BRAIN_DIR = Path.home() / ".gemini" / "antigravity" / "brain"

STATE_DIR = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local")) / "yaya-pet-antigravity"
DAEMON_INFO_FILE = STATE_DIR / "daemon.json"
SETTINGS_FILE = STATE_DIR / "settings.json"
LAYOUT_FILE = STATE_DIR / "layout.json"
USER_STATE_FILE = STATE_DIR / "state.json"
LOG_FILE = STATE_DIR / "daemon.log"

IDLE_WATCHDOG_SECONDS = 120.0
USAGE_REFRESH_SECONDS = 5.0

DEFAULT_SETTINGS: dict[str, Any] = {
    "scale": 0.7,
    "bubbleScale": 1.0,
    "bubbleStyle": "dark-pink",
    "bubbleMode": "always",
    "rareChance": 0.2,
    "soundEnabled": True,
    "soundStates": ["SUCCESS", "ERROR", "APPROVAL"],
    "usageEnabled": True,
    "reducedMotion": False,
}

COPY: dict[str, list[str]] = {
    "idle": [
        "娅娅在桌面上乖乖等你哦～",
        "现在暂时没任务呢，陪你发会儿呆～",
        "发个新任务给娅娅吧～",
    ],
    "hello": [
        "娅娅来陪你用 Antigravity 啦～",
        "随时待命，有什么任务交给我吧～",
    ],
    "thinking": [
        "正在认真想下一步怎么做呢…",
        "小脑瓜高速运转梳理思路中～",
        "让我仔细琢磨一下这个方案呢…",
    ],
    "searching": [
        "刚查完相关文件，正在整理线索呢～",
        "检索完毕，继续推进下一步哦～",
    ],
    "editing": [
        "刚刚写完一处改动，继续处理中哦～",
        "敲敲打打修改代码中呢～",
    ],
    "testing": [
        "测试刚跑完，正在核对结果哦～",
        "认真检查验证结果中呢～",
    ],
    "commanding": [
        "命令执行完啦，看看输出结果中～",
        "正在根据终端输出推进下一步哦～",
    ],
    "browsing": [
        "刚查完网页信息，正在汇总呢～",
        "资料查到啦，继续下一步哦～",
    ],
    "working": [
        "这一步搞定啦，继续努力干活中～",
        "正在汇总工具结果并推进下一步呢～",
    ],
    "waiting": [
        "这里需要你确认一下后续哦～",
        "轮到你来决定下一步啦，等你回复～",
    ],
    "success": [
        "搞定啦！本轮任务顺利完成咯～",
        "耶～这次的任务全部完成啦！",
        "完美收工！快夸夸娅娅呀～",
    ],
    "toolError": [
        "呜，刚才这一步好像没跑通呢…",
        "工具遇到一点小状况，正在想办法～",
    ],
    "error": [
        "呜呜，任务出错啦，快回来看看～",
        "遇到一点问题没跑完，需要你帮忙啦…",
    ],
    "stopped": [
        "任务已经停下来啦，休息一下～",
        "这次任务先停在这里哦～",
    ],
    "limit": [
        "内容有点多到上限啦，需要你接手哦～",
        "本轮输出已达上限咯～",
    ],
}


def log(msg: str) -> None:
    try:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        ts = time.strftime("%Y-%m-%d %H:%M:%S")
        with LOG_FILE.open("a", encoding="utf-8") as f:
            f.write(f"{ts} {msg}\n")
    except Exception:
        pass


def load_settings() -> dict[str, Any]:
    cfg = dict(DEFAULT_SETTINGS)
    try:
        if SETTINGS_FILE.is_file():
            raw = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for key in DEFAULT_SETTINGS:
                    if key in raw:
                        cfg[key] = raw[key]
    except Exception:
        pass
    return cfg


def save_settings(cfg: dict[str, Any]) -> None:
    try:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        tmp = SETTINGS_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(SETTINGS_FILE)
    except Exception as exc:
        log(f"save_settings failed: {exc}")


def write_user_state(closed_at: float | None) -> None:
    try:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        data = {"closedAt": closed_at} if closed_at is not None else {}
        USER_STATE_FILE.write_text(json.dumps(data), encoding="utf-8")
    except Exception:
        pass


def check_existing_daemon() -> bool:
    try:
        if not DAEMON_INFO_FILE.is_file():
            return False
        info = json.loads(DAEMON_INFO_FILE.read_text(encoding="utf-8"))
        port = int(info["port"])
        token = str(info["token"])
        with socket.create_connection(("127.0.0.1", port), timeout=0.35) as sock:
            sock.sendall((json.dumps({"token": token, "action": "ping"}) + "\n").encode("utf-8"))
            resp = sock.recv(256).decode("utf-8", errors="ignore").strip()
            return '"ok": true' in resp or '"ok":true' in resp
    except Exception:
        return False


def load_local_config() -> dict[str, Any]:
    try:
        if LOCAL_CONFIG_FILE.is_file():
            raw = json.loads(LOCAL_CONFIG_FILE.read_text(encoding="utf-8"))
            return raw if isinstance(raw, dict) else {}
    except Exception:
        pass
    return {}


def resolve_assets_dir() -> Path:
    candidates: list[Path] = []
    env_assets = os.environ.get("YAYA_ASSETS_DIR")
    if env_assets:
        candidates.append(Path(env_assets))
    local_cfg = load_local_config()
    if local_cfg.get("assetsDir"):
        candidates.append(Path(str(local_cfg["assetsDir"])))
    candidates.append(SCRIPTS_DIR.parent / "assets")
    candidates.append(SCRIPTS_DIR.parent.parent / "assets")
    candidates.append(Path.cwd() / "assets")
    for cand in candidates:
        if (cand / "pet-manifest.json").is_file():
            return cand
    return candidates[0] if candidates else (SCRIPTS_DIR.parent.parent / "assets")


def _prefer_pythonw(python_path: Path) -> Path:
    if os.name == "nt":
        pythonw = python_path.with_name("pythonw.exe")
        if pythonw.is_file():
            return pythonw
    return python_path


def resolve_helper_command(assets_dir: Path) -> list[str]:
    env_py = os.environ.get("YAYA_PYTHON")
    if env_py:
        p = Path(env_py)
        if p.is_file():
            return [str(_prefer_pythonw(p)), str(HELPER_SCRIPT)]

    local_cfg = load_local_config()
    cfg_py = local_cfg.get("python")
    if cfg_py:
        p = Path(str(cfg_py))
        if p.is_file():
            return [str(_prefer_pythonw(p)), str(HELPER_SCRIPT)]

    project_root = assets_dir.parent
    for cand in (
        project_root / ".build" / "venv" / "Scripts" / "pythonw.exe",
        project_root / ".build" / "venv" / "Scripts" / "python.exe",
        project_root / ".build" / "venv" / "bin" / "python",
    ):
        if cand.is_file():
            return [str(cand), str(HELPER_SCRIPT)]

    return [str(_prefer_pythonw(Path(sys.executable))), str(HELPER_SCRIPT)]


def pick_copy(group: str, seq: int) -> str:
    variants = COPY.get(group) or COPY["working"]
    return variants[seq % len(variants)]


def format_tokens(count: int) -> str:
    if count >= 1_000_000:
        return f"{count / 1_000_000:.2f}M"
    if count >= 1_000:
        return f"{round(count / 1_000)}K"
    return str(count)


def _parse_transcript_ctx(path: Path) -> int | None:
    """Return latest context token count (input + cache_read) from a transcript, or 0 if no responses yet."""
    if not path.is_file():
        return None
    try:
        lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
        for line in reversed(lines):
            if "input_tokens" not in line and "cache_read_tokens" not in line:
                continue
            try:
                obj = json.loads(line)
            except Exception:
                continue
            inp = int(obj.get("input_tokens") or 0)
            cache_r = int(obj.get("cache_read_tokens") or 0)
            if inp + cache_r > 0:
                return inp + cache_r
        return 0
    except Exception:
        return None


def _find_newest_transcript() -> Path | None:
    if not AGY_BRAIN_DIR.is_dir():
        return None
    try:
        found = list(AGY_BRAIN_DIR.glob("*/.system_generated/logs/transcript.jsonl"))
        if not found:
            return None
        return max(found, key=lambda x: x.stat().st_mtime)
    except Exception:
        return None


def read_antigravity_usage(
    active_transcript: str | None = None,
    active_set_at: float = 0.0,
) -> tuple[str, str | None]:
    """Read local Antigravity context usage, always following the active or most recently updated conversation."""
    now = time.time()
    active_path = Path(active_transcript) if active_transcript else None
    newest_path = _find_newest_transcript()

    target: Path | None = None
    if active_path and newest_path:
        # If a hook JUST switched us to a brand-new conversation (<15s ago) whose file isn't written yet
        # or is still newer/equal, stick to active_path; otherwise follow whichever file was modified most recently.
        if not active_path.is_file():
            if now - active_set_at < 15.0:
                return "上下文剩余 100% · 新对话", str(active_path)
            target = newest_path
        else:
            try:
                a_mt = active_path.stat().st_mtime
                n_mt = newest_path.stat().st_mtime
                if n_mt > a_mt + 0.5 and (now - active_set_at > 5.0):
                    target = newest_path
                else:
                    target = active_path
            except Exception:
                target = newest_path
    elif active_path:
        if not active_path.is_file():
            return "上下文剩余 100% · 新对话", str(active_path)
        target = active_path
    else:
        target = newest_path

    if target is None:
        return "AGY 上下文剩余 100%", None

    ctx = _parse_transcript_ctx(target)
    if ctx is None or ctx == 0:
        return "上下文剩余 100% · 新对话", str(target)

    rem_pct = max(0, min(100, round((1.0 - ctx / CONTEXT_WINDOW_TOKENS) * 100)))
    return f"上下文剩余 {rem_pct}% · 已用 {format_tokens(ctx)}", str(target)


def classify_tool(tool_name: str, args_obj: Any) -> tuple[str, str]:
    name = (tool_name or "").lower().strip()
    args_str = ""
    if isinstance(args_obj, dict):
        args_str = " ".join(str(v) for v in args_obj.values()).lower()
    elif isinstance(args_obj, str):
        args_str = args_obj.lower()

    if any(k in name for k in ("browser", "search_web", "web", "fetch")):
        return "browsing", "浏览检索"
    if any(k in name for k in ("edit", "write", "replace")):
        return "editing", "修改代码"
    if any(k in name for k in ("read", "view", "grep", "find", "list")):
        return "searching", "查找线索"
    if any(k in name for k in ("command", "terminal", "shell")):
        if any(t in args_str for t in ("pytest", "unittest", "npm test", "vitest", "jest")):
            return "testing", "运行测试"
        return "commanding", "执行命令"
    return "working", "处理任务"


class AntigravityPetDaemon:
    def __init__(self) -> None:
        self.token = secrets.token_hex(16)
        self.settings = load_settings()
        self.lock = threading.Lock()
        self.stop_event = threading.Event()
        self.helper_proc: subprocess.Popen[str] | None = None
        self.helper_ready = False
        self.pending_messages: list[dict[str, Any]] = []
        self.seq = 0
        self.current_state = "IDLE"
        self.last_activity_at = time.monotonic()
        self.last_transcript_path: str | None = None
        self.last_transcript_set_at: float = 0.0
        self.last_usage_summary = ""
        self.server_sock: socket.socket | None = None
        self.port = 0

    def _make_msg(self, kind: str, **payload: Any) -> dict[str, Any]:
        return {
            "protocolVersion": PROTOCOL_VERSION,
            "kind": kind,
            "timestamp": int(time.time() * 1000),
            **payload,
        }

    def send_helper(self, kind: str, **payload: Any) -> None:
        msg = self._make_msg(kind, **payload)
        with self.lock:
            if not self.helper_proc or self.helper_proc.poll() is not None or not self.helper_ready:
                if len(self.pending_messages) >= 64:
                    self.pending_messages.pop(0)
                self.pending_messages.append(msg)
                return
            self._write_helper_locked(msg)

    def _write_helper_locked(self, msg: dict[str, Any]) -> None:
        if not self.helper_proc or not self.helper_proc.stdin:
            return
        try:
            self.helper_proc.stdin.write(json.dumps(msg, ensure_ascii=False) + "\n")
            self.helper_proc.stdin.flush()
        except Exception as exc:
            log(f"write_helper error: {exc}")

    def _build_config_payload(self) -> dict[str, Any]:
        return {
            "scale": float(self.settings.get("scale", 0.7)),
            "bubbleScale": float(self.settings.get("bubbleScale", 1.0)),
            "bubbleStyle": str(self.settings.get("bubbleStyle", "dark-pink")),
            "bubbleMode": str(self.settings.get("bubbleMode", "always")),
            "rareChance": float(self.settings.get("rareChance", 0.2)),
            "soundEnabled": bool(self.settings.get("soundEnabled", True)),
            "soundStates": list(self.settings.get("soundStates", ["SUCCESS", "ERROR", "APPROVAL"])),
            "usageEnabled": bool(self.settings.get("usageEnabled", True)),
            "reducedMotion": bool(self.settings.get("reducedMotion", False)),
        }

    def refresh_usage(self, force: bool = False) -> None:
        if not self.settings.get("usageEnabled", True) and not force:
            return
        summary, resolved_path = read_antigravity_usage(
            self.last_transcript_path,
            self.last_transcript_set_at,
        )
        if resolved_path and resolved_path != self.last_transcript_path:
            self.last_transcript_path = resolved_path
        if force or summary != self.last_usage_summary:
            self.last_usage_summary = summary
            self.send_helper("usage", summary=summary)

    def _schedule_delayed_usage_refresh(self, delay_s: float = 1.2) -> None:
        t = threading.Timer(delay_s, lambda: self.refresh_usage(force=False))
        t.daemon = True
        t.start()

    def start_helper(self) -> None:
        assets_dir = resolve_assets_dir()
        cmd = resolve_helper_command(assets_dir)
        env = dict(os.environ)
        env.pop("ELECTRON_RUN_AS_NODE", None)
        env["YAYA_HOST_NAME"] = HOST_NAME
        env["YAYA_USAGE_LABEL"] = USAGE_LABEL
        env["YAYA_LAYOUT_PATH"] = str(LAYOUT_FILE)
        env["YAYA_ASSETS_DIR"] = str(assets_dir)
        env["YAYA_DEFAULT_X_OFFSET"] = str(DEFAULT_X_OFFSET)
        env["YAYA_SCALE"] = str(self.settings.get("scale", 0.7))
        env["YAYA_BUBBLE_SCALE"] = str(self.settings.get("bubbleScale", 1.0))
        env["YAYA_BUBBLE_STYLE"] = str(self.settings.get("bubbleStyle", "dark-pink"))
        env["YAYA_BUBBLE_MODE"] = str(self.settings.get("bubbleMode", "always"))
        env["YAYA_RARE_CHANCE"] = str(self.settings.get("rareChance", 0.2))
        env["YAYA_SOUND_ENABLED"] = "1" if self.settings.get("soundEnabled", True) else "0"
        env["YAYA_SOUND_STATES"] = ",".join(self.settings.get("soundStates", ["SUCCESS", "ERROR", "APPROVAL"]))
        env["YAYA_USAGE_ENABLED"] = "1" if self.settings.get("usageEnabled", True) else "0"
        env["YAYA_REDUCED_MOTION"] = "1" if self.settings.get("reducedMotion", False) else "0"

        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        log(f"launching Antigravity helper: {cmd}")
        proc = subprocess.Popen(
            cmd,
            cwd=str(SCRIPTS_DIR),
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=creationflags,
        )
        with self.lock:
            self.helper_proc = proc
            self.helper_ready = False

        threading.Thread(target=self._read_helper_stdout, args=(proc,), daemon=True).start()
        threading.Thread(target=self._read_helper_stderr, args=(proc,), daemon=True).start()

    def _read_helper_stderr(self, proc: subprocess.Popen[str]) -> None:
        if not proc.stderr:
            return
        for line in proc.stderr:
            text = line.strip()
            if text:
                log(f"helper stderr: {text[:400]}")

    def _read_helper_stdout(self, proc: subprocess.Popen[str]) -> None:
        if not proc.stdout:
            return
        for raw in proc.stdout:
            line = raw.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except Exception:
                continue
            kind = msg.get("kind")
            if kind == "ready":
                log("Antigravity helper ready")
                with self.lock:
                    self.helper_ready = True
                    self._write_helper_locked(self._make_msg("config", **self._build_config_payload()))
                    self._write_helper_locked(
                        self._make_msg(
                            "state",
                            state="IDLE",
                            message=pick_copy("hello", 0),
                            detail=f"{HOST_NAME} · 待机中",
                        )
                    )
                    for queued in self.pending_messages:
                        self._write_helper_locked(queued)
                    self.pending_messages.clear()
                self.refresh_usage(force=True)
            elif kind == "refresh_usage":
                self.refresh_usage(force=True)
            elif kind == "settings":
                changed = False
                for key in ("scale", "bubbleScale", "bubbleStyle", "bubbleMode", "rareChance", "soundEnabled", "usageEnabled", "reducedMotion"):
                    if key in msg:
                        self.settings[key] = msg[key]
                        changed = True
                if changed:
                    save_settings(self.settings)
                    if msg.get("usageEnabled"):
                        self.refresh_usage(force=True)
            elif kind == "closed":
                log("Antigravity helper closed by user")
                write_user_state(time.time())
                self.stop_event.set()
                break

        if not self.stop_event.is_set():
            log(f"Antigravity helper exited code={proc.poll()}")
            self.stop_event.set()

    def handle_hook_event(self, event: str, payload: dict[str, Any]) -> None:
        self.seq += 1
        self.last_activity_at = time.monotonic()

        new_tpath: str | None = None
        if payload.get("transcriptPath"):
            new_tpath = str(payload["transcriptPath"])
        elif payload.get("conversationId"):
            cid = str(payload["conversationId"]).strip()
            if cid:
                new_tpath = str(AGY_BRAIN_DIR / cid / ".system_generated" / "logs" / "transcript.jsonl")

        if new_tpath and new_tpath != self.last_transcript_path:
            self.last_transcript_path = new_tpath
            self.last_transcript_set_at = time.time()
            self.refresh_usage(force=True)
        elif new_tpath:
            self.last_transcript_set_at = time.time()

        ev = (event or payload.get("hookEventName") or "").strip()
        log(f"hook event={ev} conv={str(payload.get('conversationId') or '')[:8]}")

        if ev == "SessionStart":
            write_user_state(None)
            self.current_state = "IDLE"
            self.send_helper("state", state="IDLE", message=pick_copy("hello", self.seq), detail=f"{HOST_NAME} · 待机中")
            self.refresh_usage(force=True)
            return

        if ev == "PreInvocation":
            self.current_state = "THINKING"
            self.send_helper("state", state="THINKING", message=pick_copy("thinking", self.seq), detail=f"{HOST_NAME} · 思考中")
            self.refresh_usage()
            return

        if ev == "PostToolUse":
            tool_call = payload.get("toolCall") if isinstance(payload.get("toolCall"), dict) else {}
            tool_name = str(tool_call.get("name") or "")
            tool_args = tool_call.get("args")
            err = payload.get("error")
            if err:
                self.current_state = "THINKING"
                self.send_helper(
                    "pulse",
                    state="ERROR",
                    ttlMs=2800,
                    resumeState="THINKING",
                    message=pick_copy("toolError", self.seq),
                    detail=f"{HOST_NAME} · 工具异常",
                )
            else:
                group, stage = classify_tool(tool_name, tool_args)
                self.current_state = "WORKING"
                self.send_helper("state", state="WORKING", message=pick_copy(group, self.seq), detail=f"{HOST_NAME} · {stage}")
            self.refresh_usage()
            return

        if ev == "PostInvocation":
            self.current_state = "WORKING"
            self.send_helper("state", state="WORKING", message=pick_copy("working", self.seq), detail=f"{HOST_NAME} · 执行中")
            self.refresh_usage()
            self._schedule_delayed_usage_refresh(1.2)
            return

        if ev == "Stop":
            reason = str(payload.get("terminationReason") or "").upper()
            err = payload.get("error")
            if reason == "ERROR" or bool(err):
                self.current_state = "IDLE"
                self.send_helper(
                    "pulse",
                    state="ERROR",
                    ttlMs=4500,
                    resumeState="IDLE",
                    message=pick_copy("error", self.seq),
                    detail=f"{HOST_NAME} · 任务出错",
                )
            elif reason == "USER_CANCELED":
                self.current_state = "IDLE"
                self.send_helper("state", state="IDLE", message=pick_copy("stopped", self.seq), detail=f"{HOST_NAME} · 已暂停")
            elif reason in ("MAX_TOKEN_BUDGET_EXCEEDED", "MAX_INVOCATIONS", "MAX_FORCED_INVOCATIONS"):
                self.current_state = "WAITING"
                self.send_helper("state", state="WAITING", message=pick_copy("limit", self.seq), detail=f"{HOST_NAME} · 达到上限")
            else:
                self.current_state = "IDLE"
                self.send_helper(
                    "pulse",
                    state="SUCCESS",
                    ttlMs=4200,
                    resumeState="IDLE",
                    message=pick_copy("success", self.seq),
                    detail=f"{HOST_NAME} · 已完成",
                )
            self.refresh_usage(force=True)
            self._schedule_delayed_usage_refresh(1.2)

    def _background_loop(self) -> None:
        last_usage_poll = 0.0
        while not self.stop_event.wait(3.0):
            now = time.monotonic()
            if self.current_state in ("THINKING", "WORKING") and (now - self.last_activity_at > IDLE_WATCHDOG_SECONDS):
                self.current_state = "IDLE"
                self.send_helper("state", state="IDLE", message=pick_copy("idle", self.seq), detail=f"{HOST_NAME} · 待机中")
            if now - last_usage_poll >= USAGE_REFRESH_SECONDS:
                last_usage_poll = now
                self.refresh_usage()

    def _handle_client(self, conn: socket.socket) -> None:
        try:
            conn.settimeout(1.0)
            chunks: list[bytes] = []
            while True:
                data = conn.recv(65536)
                if not data:
                    break
                chunks.append(data)
                if b"\n" in data:
                    break
            raw = b"".join(chunks).decode("utf-8", errors="replace").strip()
            if not raw:
                return
            msg = json.loads(raw.splitlines()[0])
            if not isinstance(msg, dict) or msg.get("token") != self.token:
                conn.sendall(b'{"ok":false,"error":"unauthorized"}\n')
                return
            action = msg.get("action")
            if action == "ping":
                conn.sendall(b'{"ok":true,"action":"pong"}\n')
                return
            if action == "shutdown":
                conn.sendall(b'{"ok":true,"action":"shutdown"}\n')
                self.stop_event.set()
                return
            if action == "event":
                event = str(msg.get("event") or "")
                payload = msg.get("payload") if isinstance(msg.get("payload"), dict) else {}
                self.handle_hook_event(event, payload)
                conn.sendall(b'{"ok":true}\n')
                return
            conn.sendall(b'{"ok":false,"error":"unknown_action"}\n')
        except Exception as exc:
            log(f"client error: {exc}")
        finally:
            try:
                conn.close()
            except Exception:
                pass

    def run(self) -> int:
        if check_existing_daemon():
            return 0

        STATE_DIR.mkdir(parents=True, exist_ok=True)
        write_user_state(None)

        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind(("127.0.0.1", 0))
        srv.listen(16)
        srv.settimeout(0.5)
        self.server_sock = srv
        self.port = srv.getsockname()[1]

        info = {"pid": os.getpid(), "port": self.port, "token": self.token, "startedAt": time.time()}
        tmp = DAEMON_INFO_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(info), encoding="utf-8")
        tmp.replace(DAEMON_INFO_FILE)
        log(f"Antigravity daemon started pid={os.getpid()} port={self.port}")

        self.start_helper()
        threading.Thread(target=self._background_loop, daemon=True).start()

        try:
            while not self.stop_event.is_set():
                try:
                    conn, _ = srv.accept()
                except socket.timeout:
                    continue
                except OSError:
                    break
                threading.Thread(target=self._handle_client, args=(conn,), daemon=True).start()
        finally:
            self.cleanup()
        return 0

    def cleanup(self) -> None:
        log("Antigravity daemon shutting down")
        try:
            if self.server_sock:
                self.server_sock.close()
        except Exception:
            pass
        try:
            if DAEMON_INFO_FILE.is_file():
                info = json.loads(DAEMON_INFO_FILE.read_text(encoding="utf-8"))
                if info.get("pid") == os.getpid():
                    DAEMON_INFO_FILE.unlink(missing_ok=True)
        except Exception:
            pass
        with self.lock:
            proc = self.helper_proc
        if proc and proc.poll() is None:
            try:
                if proc.stdin:
                    proc.stdin.write(json.dumps(self._make_msg("shutdown", reason="daemon-stop")) + "\n")
                    proc.stdin.flush()
                    proc.stdin.close()
            except Exception:
                pass
            try:
                proc.wait(timeout=3.0)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass


if __name__ == "__main__":
    raise SystemExit(AntigravityPetDaemon().run())
