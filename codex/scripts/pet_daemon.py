"""Dedicated Codex-only daemon for Yaya desktop pet with real Codex remaining quota display."""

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
HOST_NAME = "Codex"
USAGE_LABEL = "Codex 用量剩余"
DEFAULT_X_OFFSET = -270

SCRIPTS_DIR = Path(__file__).resolve().parent
HELPER_SCRIPT = SCRIPTS_DIR / "pet_helper.py"
LOCAL_CONFIG_FILE = SCRIPTS_DIR.parent / "pet_config.json"
CODEX_SESSIONS_DIR = Path.home() / ".codex" / "sessions"

STATE_DIR = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local")) / "yaya-pet-codex"
DAEMON_INFO_FILE = STATE_DIR / "daemon.json"
SETTINGS_FILE = STATE_DIR / "settings.json"
LAYOUT_FILE = STATE_DIR / "layout.json"
USER_STATE_FILE = STATE_DIR / "state.json"
LOG_FILE = STATE_DIR / "daemon.log"

IDLE_WATCHDOG_SECONDS = 120.0
USAGE_REFRESH_SECONDS = 15.0
ROLLOUT_POLL_SECONDS = 0.35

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
        "发个新任务给 Codex 吧～",
    ],
    "hello": [
        "娅娅来陪你用 Codex 啦～",
        "随时待命，有什么任务交给我吧～",
    ],
    "thinking": [
        "正在认真想下一步怎么做呢…",
        "小脑瓜高速运转梳理思路中～",
        "让我仔细琢磨一下这个方案呢…",
    ],
    "searching": [
        "正在项目里帮你翻找相关内容呢～",
        "仔细检索代码和资料中哦～",
    ],
    "editing": [
        "敲敲打打修改代码中哦～",
        "正在把改动稳稳写进去呢～",
    ],
    "testing": [
        "正在跑测试检查结果呢～",
        "认真验证改动有没有问题哦～",
    ],
    "commanding": [
        "终端跑起来啦，正在执行命令哦～",
        "正在运行项目命令，盯紧输出中～",
    ],
    "browsing": [
        "正在查网页和资料呢～",
        "帮你在浏览器里看看情况哦～",
    ],
    "working": [
        "娅娅正在努力干活中哦～",
        "这一步正在认真处理呢～",
    ],
    "result": [
        "这一步搞定啦，整理刚才的结果中～",
        "正在汇总结果并确认下一步呢～",
    ],
    "waiting": [
        "这里需要你确认一下后续哦～",
        "轮到你来决定下一步啦，等你回复～",
    ],
    "approval": [
        "有个操作需要你确认一下哦～",
        "等你点一下批准就能继续干活啦～",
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


def _format_window_label(window_minutes: Any) -> str:
    try:
        mins = int(window_minutes)
    except Exception:
        return ""
    if mins <= 0:
        return ""
    if mins % 1440 == 0:
        return f"{mins // 1440}天"
    if mins % 60 == 0:
        return f"{mins // 60}h"
    return f"{mins}m"


def _format_limit_part(bucket: Any, now_ts: float) -> str | None:
    if not isinstance(bucket, dict):
        return None
    used = bucket.get("used_percent")
    if used is None:
        return None
    try:
        used_f = float(used)
    except Exception:
        return None
    resets_at = bucket.get("resets_at")
    if resets_at is not None:
        try:
            if now_ts >= float(resets_at):
                rem = 100
            else:
                rem = max(0, min(100, round(100.0 - used_f)))
        except Exception:
            rem = max(0, min(100, round(100.0 - used_f)))
    else:
        rem = max(0, min(100, round(100.0 - used_f)))

    win_lbl = _format_window_label(bucket.get("window_minutes"))
    if win_lbl:
        return f"{win_lbl} {rem}%"
    return f"{rem}%"


def read_codex_usage(preferred_transcript: str | None = None) -> str:
    """Read real Codex remaining rate-limit % from local rollout JSONL logs."""
    candidates: list[Path] = []
    if preferred_transcript:
        p = Path(preferred_transcript)
        if p.is_file():
            candidates.append(p)
    if CODEX_SESSIONS_DIR.is_dir():
        try:
            files = sorted(CODEX_SESSIONS_DIR.rglob("*.jsonl"), key=lambda x: x.stat().st_mtime, reverse=True)
            for f in files[:15]:
                if f not in candidates:
                    candidates.append(f)
        except Exception:
            pass

    now_ts = time.time()
    for path in candidates:
        try:
            lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
            for line in reversed(lines):
                if "rate_limits" not in line:
                    continue
                try:
                    obj = json.loads(line)
                except Exception:
                    continue
                payload = obj.get("payload") if isinstance(obj.get("payload"), dict) else obj
                if not isinstance(payload, dict):
                    continue
                rl = payload.get("rate_limits")
                if not isinstance(rl, dict):
                    continue
                parts: list[str] = []
                p1 = _format_limit_part(rl.get("primary"), now_ts)
                p2 = _format_limit_part(rl.get("secondary"), now_ts)
                if p1:
                    parts.append(p1)
                if p2:
                    parts.append(p2)
                credits = rl.get("credits") if isinstance(rl.get("credits"), dict) else {}
                if credits.get("unlimited"):
                    return "Codex 额度 · Unlimited"
                if parts:
                    summary = "Codex 剩余 " + " · ".join(parts)
                    if credits.get("has_credits"):
                        bal = str(credits.get("balance") or "").strip()
                        if bal and bal not in ("0", "0.0", "0.00"):
                            summary += f" · 点数 {bal}"
                    return summary
        except Exception:
            continue
    return "Codex 用量 · 等待会话记录"


def classify_tool(tool_name: str, args_obj: Any) -> tuple[str, str, str]:
    name = (tool_name or "").lower().strip()
    args_str = ""
    if isinstance(args_obj, dict):
        args_str = " ".join(str(v) for v in args_obj.values()).lower()
    elif isinstance(args_obj, str):
        args_str = args_obj.lower()

    if any(k in name for k in ("ask", "request_user", "approval", "confirm")):
        return "WAITING", "approval", "等待确认"
    if any(k in name for k in ("browser", "web", "fetch")):
        return "WORKING", "browsing", "浏览检索"
    if any(k in name for k in ("edit", "write", "patch", "replace")):
        return "WORKING", "editing", "修改代码"
    if any(k in name for k in ("read", "view", "grep", "glob", "find", "search", "list")):
        return "WORKING", "searching", "查找线索"
    if any(k in name for k in ("bash", "shell", "exec", "command", "terminal")):
        if any(t in args_str for t in ("pytest", "unittest", "npm test", "vitest", "jest", "cargo test")):
            return "WORKING", "testing", "运行测试"
        return "WORKING", "commanding", "执行命令"
    return "WORKING", "working", "处理任务"


class CodexPetDaemon:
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
        self.last_usage_summary = ""
        self.last_hook_event_at = 0.0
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
        summary = read_codex_usage(self.last_transcript_path)
        if force or summary != self.last_usage_summary:
            self.last_usage_summary = summary
            self.send_helper("usage", summary=summary)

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
        log(f"launching Codex helper: {cmd}")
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
                log("Codex helper ready")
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
                log("Codex helper closed by user")
                write_user_state(time.time())
                self.stop_event.set()
                break

        if not self.stop_event.is_set():
            log(f"Codex helper exited code={proc.poll()}")
            self.stop_event.set()

    def handle_hook_event(self, event: str, payload: dict[str, Any]) -> None:
        self.seq += 1
        self.last_activity_at = time.monotonic()
        self.last_hook_event_at = self.last_activity_at
        if payload.get("transcript_path"):
            self.last_transcript_path = str(payload["transcript_path"])

        ev = (event or payload.get("hook_event_name") or "").strip()

        if ev == "SessionStart":
            write_user_state(None)
            self.current_state = "IDLE"
            self.send_helper("state", state="IDLE", message=pick_copy("hello", self.seq), detail=f"{HOST_NAME} · 待机中")
            self.refresh_usage(force=True)
            return

        if ev == "UserPromptSubmit":
            self.current_state = "THINKING"
            self.send_helper("state", state="THINKING", message=pick_copy("thinking", self.seq), detail=f"{HOST_NAME} · 思考中")
            self.refresh_usage()
            return

        if ev == "PreToolUse":
            tool_name = str(payload.get("tool_name") or "")
            tool_input = payload.get("tool_input")
            state, group, stage = classify_tool(tool_name, tool_input)
            self.current_state = state
            self.send_helper("state", state=state, message=pick_copy(group, self.seq), detail=f"{HOST_NAME} · {stage}")
            if state == "WAITING":
                self.send_helper("alert", alert="APPROVAL")
            return

        if ev == "PostToolUse":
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
                self.current_state = "THINKING"
                self.send_helper("state", state="THINKING", message=pick_copy("result", self.seq), detail=f"{HOST_NAME} · 整理结果")
            self.refresh_usage()
            return

        if ev == "Stop":
            err = payload.get("error")
            if err:
                self.current_state = "IDLE"
                self.send_helper(
                    "pulse",
                    state="ERROR",
                    ttlMs=4500,
                    resumeState="IDLE",
                    message=pick_copy("error", self.seq),
                    detail=f"{HOST_NAME} · 任务出错",
                )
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

    def _handle_rollout_line(self, line: str) -> None:
        try:
            obj = json.loads(line)
        except Exception:
            return
        if not isinstance(obj, dict):
            return
        top_type = obj.get("type")
        payload = obj.get("payload") if isinstance(obj.get("payload"), dict) else {}
        sub_type = payload.get("type")

        # Always update live remaining quota from inline token_count events
        if top_type == "event_msg" and sub_type == "token_count":
            rl = payload.get("rate_limits")
            if isinstance(rl, dict):
                now_ts = time.time()
                parts: list[str] = []
                p1 = _format_limit_part(rl.get("primary"), now_ts)
                p2 = _format_limit_part(rl.get("secondary"), now_ts)
                if p1:
                    parts.append(p1)
                if p2:
                    parts.append(p2)
                credits = rl.get("credits") if isinstance(rl.get("credits"), dict) else {}
                if credits.get("unlimited"):
                    summary = "Codex 额度 · Unlimited"
                elif parts:
                    summary = "Codex 剩余 " + " · ".join(parts)
                    if credits.get("has_credits"):
                        bal = str(credits.get("balance") or "").strip()
                        if bal and bal not in ("0", "0.0", "0.00"):
                            summary += f" · 点数 {bal}"
                else:
                    summary = ""
                if summary and summary != self.last_usage_summary:
                    self.last_usage_summary = summary
                    if self.settings.get("usageEnabled", True):
                        self.send_helper("usage", summary=summary)
            return

        # If a Codex hook already fired in the last 0.25s, avoid duplicate state churn
        if time.monotonic() - self.last_hook_event_at < 0.25:
            return

        if top_type == "event_msg" and sub_type == "task_started":
            self.seq += 1
            self.last_activity_at = time.monotonic()
            self.current_state = "THINKING"
            self.send_helper("state", state="THINKING", message=pick_copy("thinking", self.seq), detail=f"{HOST_NAME} · 思考中")
            return

        if top_type == "response_item" and sub_type == "reasoning":
            self.last_activity_at = time.monotonic()
            if self.current_state != "THINKING":
                self.seq += 1
                self.current_state = "THINKING"
                self.send_helper("state", state="THINKING", message=pick_copy("thinking", self.seq), detail=f"{HOST_NAME} · 思考中")
            return

        if top_type == "response_item" and sub_type in ("custom_tool_call", "function_call", "web_search_call"):
            self.seq += 1
            self.last_activity_at = time.monotonic()
            tool_name = str(payload.get("name") or sub_type or "")
            tool_args = payload.get("input") or payload.get("arguments") or ""
            state, group, stage = classify_tool(tool_name, tool_args)
            self.current_state = state
            self.send_helper("state", state=state, message=pick_copy(group, self.seq), detail=f"{HOST_NAME} · {stage}")
            if state == "WAITING":
                self.send_helper("alert", alert="APPROVAL")
            return

        if top_type == "response_item" and sub_type in ("custom_tool_call_output", "function_call_output"):
            self.seq += 1
            self.last_activity_at = time.monotonic()
            self.current_state = "THINKING"
            self.send_helper("state", state="THINKING", message=pick_copy("result", self.seq), detail=f"{HOST_NAME} · 整理结果")
            return

        if top_type == "event_msg" and sub_type == "task_complete":
            self.seq += 1
            self.last_activity_at = time.monotonic()
            self.current_state = "IDLE"
            self.send_helper(
                "pulse",
                state="SUCCESS",
                ttlMs=4200,
                resumeState="IDLE",
                message=pick_copy("success", self.seq),
                detail=f"{HOST_NAME} · 已完成",
            )
            return

        if top_type == "event_msg" and sub_type == "turn_aborted":
            self.seq += 1
            self.last_activity_at = time.monotonic()
            self.current_state = "IDLE"
            self.send_helper("state", state="IDLE", message=pick_copy("idle", self.seq), detail=f"{HOST_NAME} · 已暂停")

    def _find_latest_rollouts(self) -> list[Path]:
        if not CODEX_SESSIONS_DIR.is_dir():
            return []
        try:
            # Prefer today's directory first for fast scanning, fall back to full rglob
            today_dir = CODEX_SESSIONS_DIR / time.strftime("%Y") / time.strftime("%m") / time.strftime("%d")
            if today_dir.is_dir():
                files = list(today_dir.glob("*.jsonl"))
                if files:
                    files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
                    return files[:6]
            all_files = list(CODEX_SESSIONS_DIR.rglob("*.jsonl"))
            all_files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
            return all_files[:6]
        except Exception:
            return []

    def _rollout_watcher_loop(self) -> None:
        """Tail active Codex rollout JSONL files in real time (works for Codex Desktop & CLI)."""
        offsets: dict[Path, int] = {}
        # Initialize offsets to current EOF so historical turns aren't replayed on startup
        for p in self._find_latest_rollouts():
            try:
                offsets[p] = p.stat().st_size
            except Exception:
                pass

        while not self.stop_event.wait(ROLLOUT_POLL_SECONDS):
            for p in self._find_latest_rollouts():
                try:
                    size = p.stat().st_size
                except Exception:
                    continue
                if p not in offsets:
                    # Brand-new session file created after daemon started -> read from start!
                    # (Unless it's already an old file from before startup)
                    try:
                        if p.stat().st_mtime < time.time() - 10.0:
                            offsets[p] = size
                            continue
                    except Exception:
                        pass
                    offsets[p] = 0
                prev = offsets[p]
                if size < prev:
                    prev = 0
                if size == prev:
                    continue
                try:
                    with p.open("rb") as f:
                        f.seek(prev)
                        chunk = f.read(size - prev)
                    last_nl = chunk.rfind(b"\n")
                    if last_nl < 0:
                        continue
                    complete = chunk[: last_nl + 1]
                    offsets[p] = prev + len(complete)
                    self.last_transcript_path = str(p)
                    for raw_line in complete.decode("utf-8", errors="ignore").splitlines():
                        if raw_line.strip():
                            self._handle_rollout_line(raw_line)
                except Exception as exc:
                    log(f"rollout tail error: {exc}")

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
        log(f"Codex daemon started pid={os.getpid()} port={self.port}")

        self.start_helper()
        threading.Thread(target=self._background_loop, daemon=True).start()
        threading.Thread(target=self._rollout_watcher_loop, daemon=True).start()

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
        log("Codex daemon shutting down")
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
    raise SystemExit(CodexPetDaemon().run())
