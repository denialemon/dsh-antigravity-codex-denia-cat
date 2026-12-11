"""Dedicated native always-on-top Yaya desktop pet helper for Antigravity / Codex.

Communicates over newline-delimited JSON on stdin/stdout with its host-specific daemon.
- Completely independent layout storage per host (YAYA_LAYOUT_PATH).
- No DeepSeek balance options and no "open homepage" menu item.
- Displays host-native usage remaining / token usage footer with toggle & refresh.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import sys
import threading
import time
from collections import OrderedDict
from pathlib import Path
from typing import Any

from animation_model import AnimationModel, STATES, crossfade_duration

PROTOCOL_VERSION = 1
DECODED_CACHE_LIMIT = 36
BASE_DISPLAY_PX = 300  # scale=1.0 -> 300px; default scale=0.7 -> 210px

BUBBLE_THEMES: dict[str, dict[str, tuple[int, int, int, int]]] = {
    "dark-pink": {
        "bg": (24, 26, 36, 228),
        "border": (244, 158, 194, 165),
        "title": (246, 247, 252, 255),
        "sub": (188, 194, 214, 255),
        "divider": (255, 255, 255, 36),
        "usage": (246, 186, 212, 255),
    },
    "cream-light": {
        "bg": (255, 252, 248, 242),
        "border": (235, 152, 186, 200),
        "title": (42, 36, 48, 255),
        "sub": (110, 102, 120, 255),
        "divider": (42, 36, 48, 28),
        "usage": (196, 84, 134, 255),
    },
    "sakura": {
        "bg": (255, 236, 244, 238),
        "border": (232, 124, 168, 210),
        "title": (76, 36, 56, 255),
        "sub": (132, 82, 106, 255),
        "divider": (212, 108, 150, 46),
        "usage": (198, 66, 122, 255),
    },
    "glass": {
        "bg": (18, 20, 28, 158),
        "border": (255, 255, 255, 82),
        "title": (250, 251, 255, 255),
        "sub": (210, 216, 232, 235),
        "divider": (255, 255, 255, 42),
        "usage": (248, 196, 218, 245),
    },
}

BUBBLE_STYLE_LABELS = [
    ("dark-pink", "暗夜粉边（默认）"),
    ("cream-light", "奶油白"),
    ("sakura", "樱花粉雾"),
    ("glass", "极简微透"),
]

DRAG_LINES = (
    "呀！被拎起来啦～",
    "轻点轻点，要飞起来咯～",
)


def build_ambient_copy(host_name: str) -> dict[str, tuple[str, str]]:
    return {
        "idle": ("娅娅在桌面上乖乖等你哦～", f"{host_name} · 待机中"),
        "idle_look": ("左看看右看看，有没有新任务呀～", f"{host_name} · 四处张望"),
        "lick_blink": ("舔舔小手，眨眨眼～", f"{host_name} · 舔手"),
        "thinking": ("正在认真想下一步怎么做呢…", f"{host_name} · 思考中"),
        "working": ("敲敲打打努力干活中哦～", f"{host_name} · 工作中"),
        "waiting": ("在桶里乖乖等你确认呢～", f"{host_name} · 等待确认"),
        "done": ("搞定啦！本轮任务顺利完成咯～", f"{host_name} · 已完成"),
        "error": ("呜呜，出错啦，快来看看～", f"{host_name} · 需要处理"),
        "dragging": ("呀！被拎起来啦～", f"{host_name} · 拖拽中"),
    }


def configure_stdio() -> None:
    for stream, errors in ((sys.stdin, "strict"), (sys.stdout, "backslashreplace"), (sys.stderr, "backslashreplace")):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            try:
                reconf(encoding="utf-8", errors=errors)
            except Exception:
                pass


def resolve_assets_root() -> Path:
    candidates: list[Path] = []
    env_assets = os.environ.get("YAYA_ASSETS_DIR")
    if env_assets:
        candidates.append(Path(env_assets))
    here = Path(__file__).resolve().parent
    config_file = here.parent / "pet_config.json"
    if config_file.is_file():
        try:
            cfg = json.loads(config_file.read_text(encoding="utf-8"))
            if isinstance(cfg, dict) and cfg.get("assetsDir"):
                candidates.append(Path(str(cfg["assetsDir"])))
        except Exception:
            pass
    candidates.append(here.parent / "assets")
    candidates.append(here.parent.parent / "assets")
    candidates.append(Path.cwd() / "assets")
    for cand in candidates:
        if (cand / "pet-manifest.json").is_file():
            return cand
    raise FileNotFoundError(f"Could not locate assets/pet-manifest.json in: {[str(c) for c in candidates]}")


def load_manifest(assets_root: Path) -> dict[str, Any]:
    return json.loads((assets_root / "pet-manifest.json").read_text(encoding="utf-8"))


def layout_path() -> Path:
    custom = os.environ.get("YAYA_LAYOUT_PATH")
    if custom:
        return Path(custom)
    base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
    return base / "yaya-pet-default" / "layout.json"


def load_layout() -> dict[str, Any]:
    try:
        data = json.loads(layout_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_layout(data: dict[str, Any]) -> None:
    try:
        target = layout_path()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def emit_reply(kind: str, **payload: Any) -> None:
    print(
        json.dumps(
            {
                "protocolVersion": PROTOCOL_VERSION,
                "kind": kind,
                "timestamp": int(time.time() * 1000),
                **payload,
            },
            ensure_ascii=False,
        ),
        flush=True,
    )


def parse_message(line: str) -> dict[str, Any]:
    msg = json.loads(line)
    if not isinstance(msg, dict) or msg.get("protocolVersion") != PROTOCOL_VERSION:
        raise ValueError("invalid protocol message")
    return msg


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except Exception:
        return default


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except Exception:
        return default


def _env_sound_states() -> set[str]:
    raw = os.environ.get("YAYA_SOUND_STATES", "SUCCESS,ERROR,APPROVAL")
    return {s.strip().upper() for s in raw.split(",") if s.strip()}


def play_sound_file(path: Path) -> None:
    if not path.is_file():
        return
    if sys.platform == "win32":
        try:
            import winsound

            winsound.PlaySound(
                str(path),
                winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT,
            )
        except Exception:
            pass


def run_visual(assets_root: Path) -> int:
    try:
        from PySide6.QtCore import QPoint, QRect, QRectF, QSize, Qt, QTimer, Signal, QObject
        from PySide6.QtGui import (
            QAction,
            QColor,
            QFont,
            QFontMetrics,
            QPainter,
            QPainterPath,
            QPen,
            QPixmap,
        )
        from PySide6.QtWidgets import QApplication, QMenu, QWidget
    except ImportError as exc:
        print(f"PySide6 is required for visual mode ({exc})", file=sys.stderr, flush=True)
        return 2

    host_name = os.environ.get("YAYA_HOST_NAME", "Agent")
    usage_label = os.environ.get("YAYA_USAGE_LABEL", f"{host_name} 用量")
    default_x_offset = _env_int("YAYA_DEFAULT_X_OFFSET", 0)
    ambient_copy = build_ambient_copy(host_name)

    manifest = load_manifest(assets_root)
    pet_root = assets_root / "pet"
    sounds_root = assets_root / "sounds"

    class ProtocolBridge(QObject):
        message_received = Signal(dict)
        stdin_closed = Signal()

    class FrameCache:
        def __init__(self, root: Path, limit: int = DECODED_CACHE_LIMIT) -> None:
            self.root = root
            self.limit = limit
            self._bytes: dict[str, bytes] = {}
            self._pixmaps: OrderedDict[str, QPixmap] = OrderedDict()

        def get(self, rel_path: str) -> QPixmap:
            if rel_path in self._pixmaps:
                self._pixmaps.move_to_end(rel_path)
                return self._pixmaps[rel_path]
            raw = self._bytes.get(rel_path)
            if raw is None:
                raw = (self.root / rel_path).read_bytes()
                self._bytes[rel_path] = raw
            pm = QPixmap()
            pm.loadFromData(raw, "WEBP")
            self._pixmaps[rel_path] = pm
            while len(self._pixmaps) > self.limit:
                self._pixmaps.popitem(last=False)
            return pm

    class YayaPetWindow(QWidget):
        def __init__(self) -> None:
            super().__init__(
                None,
                Qt.WindowType.FramelessWindowHint
                | Qt.WindowType.WindowStaysOnTopHint
                | Qt.WindowType.Tool,
            )
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
            self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
            self.setMouseTracking(True)
            self.setWindowTitle(f"{host_name} 娅娅桌宠")

            self.cache = FrameCache(pet_root)
            self.scale = min(1.4, max(0.35, _env_float("YAYA_SCALE", 0.7)))
            self.bubble_scale = min(1.3, max(0.8, _env_float("YAYA_BUBBLE_SCALE", 1.0)))
            env_style = os.environ.get("YAYA_BUBBLE_STYLE", "dark-pink")
            self.bubble_style = env_style if env_style in BUBBLE_THEMES else "dark-pink"
            self.bubble_mode = os.environ.get("YAYA_BUBBLE_MODE", "always")
            self.rare_chance = min(1.0, max(0.0, _env_float("YAYA_RARE_CHANCE", 0.2)))
            self.sound_enabled = os.environ.get("YAYA_SOUND_ENABLED", "1") != "0"
            self.sound_states = _env_sound_states()
            self.usage_enabled = os.environ.get("YAYA_USAGE_ENABLED", "1") != "0"
            self.reduced_motion = os.environ.get("YAYA_REDUCED_MOTION", "0") == "1"

            self.model = AnimationModel(manifest, rare_chance=self.rare_chance)
            self.status_text = ambient_copy["idle"][0]
            self.detail_text = ambient_copy["idle"][1]
            self.usage_text = ""

            self._pat_started: float = 0.0
            self._last_pat_at: float = 0.0
            self._drag_copy: str = DRAG_LINES[0]
            self._hearts: list[dict[str, float]] = []

            self._prev_pixmap: QPixmap | None = None
            self._fade_elapsed_ms: float = 0.0
            self._fade_duration_ms: float = 0.0
            self._last_clip_name: str = self.model.active_clip_name

            self._dragging_active = False
            self._drag_offset = QPoint(0, 0)
            self._press_global = QPoint(0, 0)
            self._press_local = QPoint(0, 0)
            self._bubble_above = True

            self._recompute_geometry(restore_saved=True)

            self._last_tick = time.monotonic()
            self._timer = QTimer(self)
            self._timer.setInterval(16)
            self._timer.timeout.connect(self._on_tick)
            self._timer.start()

        def _pet_size(self) -> int:
            return max(110, int(round(BASE_DISPLAY_PX * self.scale)))

        def _has_usage_row(self) -> bool:
            return self.usage_enabled and bool(self.usage_text.strip())

        def _should_show_bubble(self) -> bool:
            if self.bubble_mode == "hidden":
                return False
            if self.bubble_mode == "active":
                if self._dragging_active:
                    return True
                if self.model.manual_preview_clip is not None or self.model.idle_micro_clip_name is not None:
                    return True
                return self.model.base_state not in {"IDLE", "DISCONNECTED"} or self.model.pulse_state is not None
            return True

        def _bubble_height(self) -> int:
            if not self._should_show_bubble():
                return 0
            base_h = 74 if self._has_usage_row() else 54
            return int(round(base_h * self.bubble_scale))

        def _bubble_width(self) -> int:
            return int(round(244 * self.bubble_scale))

        def _recompute_geometry(self, *, restore_saved: bool = False) -> None:
            pet_px = self._pet_size()
            bubble_h = self._bubble_height()
            bubble_w = self._bubble_width() if bubble_h else 0
            win_w = max(pet_px + 28, bubble_w + 14)
            win_h = pet_px + (bubble_h + 18 if bubble_h else 18)

            old_geo = self.geometry()
            old_pet_rect = self._pet_rect()
            old_pet_gx = old_geo.x() + old_pet_rect.x()
            old_pet_gy = old_geo.y() + old_pet_rect.y()

            self.resize(QSize(win_w, win_h))

            screen = QApplication.primaryScreen()
            avail = screen.availableGeometry() if screen else QRect(0, 0, 1920, 1080)

            if restore_saved:
                saved = load_layout()
                if isinstance(saved.get("x"), int) and isinstance(saved.get("y"), int):
                    nx, ny = saved["x"], saved["y"]
                else:
                    nx = avail.right() - win_w - 36 + default_x_offset
                    ny = avail.bottom() - win_h - 32
                self._move_clamped(nx, ny)
            else:
                new_pet_rect = self._pet_rect()
                nx = old_pet_gx - new_pet_rect.x()
                ny = old_pet_gy - new_pet_rect.y()
                self._move_clamped(nx, ny)
            self.update()

        def _move_clamped(self, x: int, y: int) -> None:
            screens = QApplication.screens()
            target_rect = None
            center = QPoint(x + self.width() // 2, y + self.height() // 2)
            for sc in screens:
                ag = sc.availableGeometry()
                if ag.contains(center):
                    target_rect = ag
                    break
            if target_rect is None:
                primary = QApplication.primaryScreen()
                target_rect = primary.availableGeometry() if primary else QRect(0, 0, 1920, 1080)

            cx = min(max(x, target_rect.left() - 30), target_rect.right() - self.width() + 30)
            cy = min(max(y, target_rect.top()), target_rect.bottom() - self.height() + 12)
            self._bubble_above = (cy - target_rect.top()) >= 14
            self.move(cx, cy)

        def _pet_rect(self) -> QRect:
            pet_px = self._pet_size()
            bubble_h = self._bubble_height()
            px = (self.width() - pet_px) // 2
            py = (bubble_h + 12) if (bubble_h and self._bubble_above) else 10
            return QRect(px, py, pet_px, pet_px)

        def _bubble_rect(self) -> QRect:
            bubble_h = self._bubble_height()
            if not bubble_h:
                return QRect()
            bw = min(self.width() - 8, self._bubble_width())
            bx = (self.width() - bw) // 2
            by = 4 if self._bubble_above else (self._pet_rect().bottom() + 6)
            return QRect(bx, by, bw, bubble_h)

        def _play_sound(self, kind: str) -> None:
            if not self.sound_enabled:
                return
            if kind in {"SUCCESS", "ERROR", "APPROVAL"} and kind not in self.sound_states:
                return
            filename = {
                "SUCCESS": "success.wav",
                "ERROR": "error.wav",
                "APPROVAL": "approval.wav",
            }.get(kind)
            if filename:
                play_sound_file(sounds_root / filename)

        def _trigger_head_pat(self) -> None:
            now = time.monotonic()
            if now - self._last_pat_at < 0.85:
                return
            self._last_pat_at = now
            self._pat_started = now

            pet_r = self._pet_rect()
            cx = pet_r.center().x()
            top_y = pet_r.top() + pet_r.height() * 0.22
            for i in range(4):
                self._hearts.append({
                    "x": cx + random.uniform(-pet_r.width() * 0.24, pet_r.width() * 0.24),
                    "y": top_y + random.uniform(-6, 12),
                    "vx": random.uniform(-14.0, 14.0),
                    "vy": random.uniform(-48.0, -32.0),
                    "age": -i * 0.08,
                    "life": 1.25,
                    "size": random.uniform(12.0, 16.0),
                })
            self.update()

        def _display_copy(self) -> tuple[str, str]:
            if self._dragging_active:
                return self._drag_copy, f"{host_name} · 拖拽中"
            if self.model.manual_preview_clip is not None:
                clip = self.model.manual_preview_clip
                return ambient_copy.get(clip, (self.status_text, f"预览 · {clip}"))
            if self.model.idle_micro_clip_name is not None:
                clip = self.model.idle_micro_clip_name
                return ambient_copy.get(clip, (self.status_text, self.detail_text))
            if self.model.active_clip_name == "lick_blink":
                return self.status_text, f"{self.detail_text} · 舔手"
            return self.status_text, self.detail_text

        def _on_tick(self) -> None:
            now = time.monotonic()
            dt_s = max(0.001, now - self._last_tick)
            dt_ms = max(1, int(dt_s * 1000))
            self._last_tick = now
            now_ms = int(now * 1000)

            old_frame = self.model.frame
            old_clip = self.model.active_clip_name
            changed = self.model.tick(dt_ms, now_ms, reduced_motion=self.reduced_motion)

            if self.model.active_clip_name != old_clip:
                fade_s = crossfade_duration(old_clip, self.model.active_clip_name, self.model.drag_clip)
                if fade_s:
                    self._prev_pixmap = self.cache.get(old_frame)
                    self._fade_duration_ms = fade_s * 1000.0
                    self._fade_elapsed_ms = 0.0
                else:
                    self._prev_pixmap = None
                    self._fade_duration_ms = 0.0
                self._last_clip_name = self.model.active_clip_name
                if self.bubble_mode == "active":
                    self._recompute_geometry()
                changed = True

            if self._prev_pixmap is not None and self._fade_duration_ms > 0:
                self._fade_elapsed_ms += dt_ms
                if self._fade_elapsed_ms >= self._fade_duration_ms:
                    self._prev_pixmap = None
                    self._fade_duration_ms = 0.0
                changed = True

            if self._hearts:
                alive = []
                for h in self._hearts:
                    h["age"] += dt_s
                    if h["age"] >= 0:
                        h["x"] += h["vx"] * dt_s
                        h["y"] += h["vy"] * dt_s
                    if h["age"] < h["life"]:
                        alive.append(h)
                self._hearts = alive
                changed = True

            if self._pat_started > 0 and now - self._pat_started < 0.55:
                changed = True

            if changed:
                self.update()

        def handle_protocol_message(self, msg: dict[str, Any]) -> None:
            kind = msg.get("kind")
            now_ms = int(time.monotonic() * 1000)
            old_clip = self.model.active_clip_name
            old_frame = self.model.frame

            if kind == "ping":
                emit_reply("pong", clip=self.model.active_clip_name, state=self.model.base_state)
                return
            if kind == "shutdown":
                save_layout({"x": self.x(), "y": self.y()})
                QApplication.quit()
                return
            if kind == "usage":
                new_usage = str(msg.get("summary") or "")
                had_row = self._has_usage_row()
                self.usage_text = new_usage
                if had_row != self._has_usage_row():
                    self._recompute_geometry()
                else:
                    self.update()
                return
            if kind == "alert":
                if msg.get("alert") == "APPROVAL":
                    self._play_sound("APPROVAL")
                return
            if kind == "config":
                size_changed = False
                if "scale" in msg:
                    new_scale = min(1.4, max(0.35, float(msg["scale"])))
                    if abs(new_scale - self.scale) > 1e-3:
                        self.scale = new_scale
                        size_changed = True
                if "bubbleScale" in msg:
                    new_bs = min(1.3, max(0.8, float(msg["bubbleScale"])))
                    if abs(new_bs - self.bubble_scale) > 1e-3:
                        self.bubble_scale = new_bs
                        size_changed = True
                if msg.get("bubbleStyle") in BUBBLE_THEMES:
                    self.bubble_style = str(msg["bubbleStyle"])
                if msg.get("bubbleMode") in {"always", "active", "hidden"}:
                    if msg["bubbleMode"] != self.bubble_mode:
                        self.bubble_mode = str(msg["bubbleMode"])
                        size_changed = True
                if "rareChance" in msg:
                    self.rare_chance = min(1.0, max(0.0, float(msg["rareChance"])))
                    self.model.set_rare_chance(self.rare_chance)
                if "soundEnabled" in msg:
                    self.sound_enabled = bool(msg["soundEnabled"])
                if isinstance(msg.get("soundStates"), list):
                    self.sound_states = {str(s).upper() for s in msg["soundStates"]}
                if "usageEnabled" in msg:
                    new_ue = bool(msg["usageEnabled"])
                    if new_ue != self.usage_enabled:
                        self.usage_enabled = new_ue
                        size_changed = True
                if "reducedMotion" in msg:
                    self.reduced_motion = bool(msg["reducedMotion"])
                if size_changed:
                    self._recompute_geometry()
                self.update()
                return

            if kind == "state":
                state = str(msg.get("state", "IDLE"))
                if state in STATES:
                    prev_state = self.model.base_state
                    self.model.apply_state(state)
                    self.status_text = str(msg.get("message") or ambient_copy.get(self.model.state_map.get(state, "idle"), ("", ""))[0])
                    self.detail_text = str(msg.get("detail") or f"{host_name} · 娅娅")
                    if state == "ERROR" and prev_state != "ERROR":
                        self._play_sound("ERROR")
                    self._trigger_fade_if_changed(old_clip, old_frame)
                    self._recompute_geometry()
                    return

            if kind == "pulse":
                state = str(msg.get("state", "SUCCESS"))
                if state in STATES:
                    self.model.apply_pulse(
                        state,
                        int(msg.get("ttlMs", 3200)),
                        now_ms,
                        resume_state=msg.get("resumeState"),
                    )
                    self.status_text = str(msg.get("message") or self.status_text)
                    self.detail_text = str(msg.get("detail") or self.detail_text)
                    if state in {"SUCCESS", "ERROR"}:
                        self._play_sound(state)
                    self._trigger_fade_if_changed(old_clip, old_frame)
                    self._recompute_geometry()
                    return

        def _trigger_fade_if_changed(self, old_clip: str, old_frame: str) -> None:
            if self.model.active_clip_name != old_clip:
                fade_s = crossfade_duration(old_clip, self.model.active_clip_name, self.model.drag_clip)
                if fade_s:
                    self._prev_pixmap = self.cache.get(old_frame)
                    self._fade_duration_ms = fade_s * 1000.0
                    self._fade_elapsed_ms = 0.0
                else:
                    self._prev_pixmap = None
                    self._fade_duration_ms = 0.0
                self._last_clip_name = self.model.active_clip_name

        def paintEvent(self, _event: Any) -> None:
            painter = QPainter(self)
            try:
                self._paint_contents(painter)
            finally:
                painter.end()

        def _paint_contents(self, painter: Any) -> None:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

            pet_rect = QRectF(self._pet_rect())
            if not self.reduced_motion and self._pat_started > 0:
                elapsed = time.monotonic() - self._pat_started
                if 0.0 <= elapsed < 0.48:
                    wave = math.sin(elapsed * math.pi / 0.24) * math.exp(-4.5 * elapsed)
                    sy = 1.0 - 0.06 * wave
                    sx = 1.0 + 0.05 * wave
                    nw = pet_rect.width() * sx
                    nh = pet_rect.height() * sy
                    pet_rect = QRectF(
                        pet_rect.center().x() - nw / 2.0,
                        pet_rect.bottom() - nh,
                        nw,
                        nh,
                    )

            cur_pm = self.cache.get(self.model.frame)
            if self._prev_pixmap is not None and self._fade_duration_ms > 0:
                t = min(1.0, max(0.0, self._fade_elapsed_ms / self._fade_duration_ms))
                painter.setOpacity(1.0 - t)
                painter.drawPixmap(pet_rect, self._prev_pixmap, QRectF(self._prev_pixmap.rect()))
                painter.setOpacity(t)
                painter.drawPixmap(pet_rect, cur_pm, QRectF(cur_pm.rect()))
                painter.setOpacity(1.0)
            else:
                painter.drawPixmap(pet_rect, cur_pm, QRectF(cur_pm.rect()))

            if self._hearts:
                for h in self._hearts:
                    if h["age"] < 0:
                        continue
                    prog = min(1.0, h["age"] / h["life"])
                    alpha = int(255 * (1.0 - prog) * min(1.0, prog * 5.0))
                    if alpha <= 0:
                        continue
                    f_heart = QFont("Microsoft YaHei UI", max(9, int(round(h["size"]))))
                    f_heart.setBold(True)
                    painter.setFont(f_heart)
                    painter.setPen(QColor(255, 118, 172, alpha))
                    painter.drawText(int(h["x"]), int(h["y"]), "♥")

            if self._should_show_bubble():
                brect = self._bubble_rect()
                theme = BUBBLE_THEMES.get(self.bubble_style, BUBBLE_THEMES["dark-pink"])
                bs = self.bubble_scale

                path = QPainterPath()
                radius = 12.0 * bs
                path.addRoundedRect(QRectF(brect.adjusted(1, 1, -1, -1)), radius, radius)
                painter.fillPath(path, QColor(*theme["bg"]))
                painter.setPen(QPen(QColor(*theme["border"]), max(1.0, 1.2 * bs)))
                painter.drawPath(path)

                dot_colors = {
                    "IDLE": QColor(244, 143, 177),
                    "THINKING": QColor(126, 176, 250),
                    "WORKING": QColor(102, 206, 146),
                    "WAITING": QColor(250, 198, 72),
                    "SUCCESS": QColor(78, 214, 152),
                    "ERROR": QColor(242, 118, 118),
                }
                dot_state = self.model.pulse_state or self.model.base_state
                dot_color = dot_colors.get(dot_state, QColor(244, 143, 177))

                pad_x = int(round(11 * bs))
                dot_sz = max(7, int(round(8 * bs)))
                line1_y = brect.top() + int(round(20 * bs))
                line2_y = brect.top() + int(round(40 * bs))

                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(dot_color)
                painter.drawEllipse(brect.left() + pad_x, brect.top() + int(round(11 * bs)), dot_sz, dot_sz)

                title_text, detail_text = self._display_copy()

                font1 = QFont("Microsoft YaHei UI", max(8, int(round(9 * bs))))
                font1.setBold(True)
                painter.setFont(font1)
                painter.setPen(QColor(*theme["title"]))
                fm1 = QFontMetrics(font1)
                text_left = brect.left() + pad_x + dot_sz + int(round(6 * bs))
                line1 = fm1.elidedText(title_text, Qt.TextElideMode.ElideRight, brect.right() - text_left - pad_x)
                painter.drawText(text_left, line1_y, line1)

                font2 = QFont("Microsoft YaHei UI", max(7, int(round(8 * bs))))
                painter.setFont(font2)
                painter.setPen(QColor(*theme["sub"]))
                fm2 = QFontMetrics(font2)
                line2 = fm2.elidedText(detail_text, Qt.TextElideMode.ElideRight, brect.width() - pad_x * 2)
                painter.drawText(brect.left() + pad_x, line2_y, line2)

                if self._has_usage_row():
                    div_y = brect.top() + int(round(49 * bs))
                    painter.setPen(QPen(QColor(*theme["divider"]), 1.0))
                    painter.drawLine(brect.left() + pad_x, div_y, brect.right() - pad_x, div_y)

                    font3 = QFont("Microsoft YaHei UI", max(7, int(round(8 * bs))))
                    font3.setBold(True)
                    painter.setFont(font3)
                    painter.setPen(QColor(*theme["usage"]))
                    fm3 = QFontMetrics(font3)
                    line3 = fm3.elidedText(self.usage_text, Qt.TextElideMode.ElideRight, brect.width() - pad_x * 2)
                    painter.drawText(brect.left() + pad_x, brect.top() + int(round(65 * bs)), line3)

        def mousePressEvent(self, event: Any) -> None:
            if event.button() == Qt.MouseButton.LeftButton:
                self._press_global = event.globalPosition().toPoint()
                self._press_local = event.position().toPoint()
                self._drag_offset = self._press_global - self.frameGeometry().topLeft()
                self._dragging_active = False
                event.accept()
            elif event.button() == Qt.MouseButton.RightButton:
                self._show_context_menu(event.globalPosition().toPoint())
                event.accept()

        def mouseMoveEvent(self, event: Any) -> None:
            if event.buttons() & Qt.MouseButton.LeftButton:
                cur = event.globalPosition().toPoint()
                if not self._dragging_active and (cur - self._press_global).manhattanLength() >= 4:
                    self._dragging_active = True
                    self._drag_copy = DRAG_LINES[random.randrange(len(DRAG_LINES))]
                    self.model.start_drag()
                    self._prev_pixmap = None
                    self._fade_duration_ms = 0.0
                    if self.bubble_mode == "active":
                        self._recompute_geometry()
                if self._dragging_active:
                    dest = cur - self._drag_offset
                    self._move_clamped(dest.x(), dest.y())
                    self.update()
                event.accept()

        def mouseReleaseEvent(self, event: Any) -> None:
            if event.button() == Qt.MouseButton.LeftButton:
                if self._dragging_active:
                    self._dragging_active = False
                    self.model.end_drag()
                    save_layout({"x": self.x(), "y": self.y()})
                    if self.bubble_mode == "active":
                        self._recompute_geometry()
                    self.update()
                else:
                    pet_r = self._pet_rect()
                    if pet_r.contains(self._press_local):
                        rel_y = (self._press_local.y() - pet_r.top()) / max(1, pet_r.height())
                        if rel_y <= 0.65:
                            self._trigger_head_pat()
                event.accept()

        def _emit_setting(self, **patch: Any) -> None:
            emit_reply("settings", **patch)

        def _show_context_menu(self, global_pos: QPoint) -> None:
            menu = QMenu(self)
            header = QAction(f"娅娅桌宠 ({host_name}) · {self.model.active_clip_name}", menu)
            header.setEnabled(False)
            menu.addAction(header)
            menu.addSeparator()

            pat_act = QAction("摸摸头 ♡", menu)
            pat_act.triggered.connect(self._trigger_head_pat)
            menu.addAction(pat_act)

            preview_menu = menu.addMenu("预览动作状态")
            auto_act = QAction(f"恢复自动跟随 {host_name}", preview_menu)
            auto_act.setCheckable(True)
            auto_act.setChecked(self.model.manual_preview_clip is None)
            auto_act.triggered.connect(lambda: self._set_preview(None))
            preview_menu.addAction(auto_act)
            preview_menu.addSeparator()

            clip_labels = [
                ("idle", "待机眨眼"),
                ("idle_look", "待机张望"),
                ("thinking", "思考"),
                ("working", "工作"),
                ("waiting", "等待确认"),
                ("done", "完成庆祝"),
                ("error", "出错哭哭"),
                ("dragging", "拎起拖拽"),
                ("lick_blink", "舔手"),
            ]
            for clip_key, label in clip_labels:
                if clip_key not in self.model.clips:
                    continue
                act = QAction(label, preview_menu)
                act.setCheckable(True)
                act.setChecked(self.model.manual_preview_clip == clip_key)
                act.triggered.connect(lambda _c=False, k=clip_key: self._set_preview(k))
                preview_menu.addAction(act)

            size_menu = menu.addMenu("角色大小")
            for label, val in [("小 (50%)", 0.5), ("标准 (70%)", 0.7), ("较大 (90%)", 0.9), ("大 (115%)", 1.15)]:
                act = QAction(label, size_menu)
                act.setCheckable(True)
                act.setChecked(abs(self.scale - val) < 0.04)
                act.triggered.connect(lambda _c=False, v=val: self._set_scale(v))
                size_menu.addAction(act)

            bstyle_menu = menu.addMenu("气泡样式")
            for key, label in BUBBLE_STYLE_LABELS:
                act = QAction(label, bstyle_menu)
                act.setCheckable(True)
                act.setChecked(self.bubble_style == key)
                act.triggered.connect(lambda _c=False, k=key: self._set_bubble_style(k))
                bstyle_menu.addAction(act)

            bsize_menu = menu.addMenu("气泡大小")
            for label, val in [("小 (85%)", 0.85), ("标准 (100%)", 1.0), ("较大 (115%)", 1.15), ("大 (130%)", 1.3)]:
                act = QAction(label, bsize_menu)
                act.setCheckable(True)
                act.setChecked(abs(self.bubble_scale - val) < 0.04)
                act.triggered.connect(lambda _c=False, v=val: self._set_bubble_scale(v))
                bsize_menu.addAction(act)

            bubble_menu = menu.addMenu("气泡显示")
            for label, mode in [("常驻显示", "always"), ("仅忙碌/互动时显示", "active"), ("隐藏气泡", "hidden")]:
                act = QAction(label, bubble_menu)
                act.setCheckable(True)
                act.setChecked(self.bubble_mode == mode)
                act.triggered.connect(lambda _c=False, m=mode: self._set_bubble_mode(m))
                bubble_menu.addAction(act)

            rare_menu = menu.addMenu("舔手替换概率")
            for label, val in [("关闭 (0%)", 0.0), ("10%", 0.1), ("20% (默认)", 0.2), ("50%", 0.5), ("100%", 1.0)]:
                act = QAction(label, rare_menu)
                act.setCheckable(True)
                act.setChecked(abs(self.rare_chance - val) < 0.02)
                act.triggered.connect(lambda _c=False, v=val: self._set_rare(v))
                rare_menu.addAction(act)

            menu.addSeparator()

            sound_act = QAction("启用提示音", menu)
            sound_act.setCheckable(True)
            sound_act.setChecked(self.sound_enabled)
            sound_act.triggered.connect(self._toggle_sound)
            menu.addAction(sound_act)

            usage_act = QAction(f"显示 {usage_label}", menu)
            usage_act.setCheckable(True)
            usage_act.setChecked(self.usage_enabled)
            usage_act.triggered.connect(self._toggle_usage)
            menu.addAction(usage_act)

            ref_usage = QAction(f"刷新 {usage_label}", menu)
            ref_usage.triggered.connect(lambda: emit_reply("refresh_usage"))
            menu.addAction(ref_usage)

            rm_act = QAction("减少动态", menu)
            rm_act.setCheckable(True)
            rm_act.setChecked(self.reduced_motion)
            rm_act.triggered.connect(self._toggle_reduced_motion)
            menu.addAction(rm_act)

            menu.addSeparator()

            quit_act = QAction("隐藏桌宠（本次退出）", menu)
            quit_act.triggered.connect(self._user_close)
            menu.addAction(quit_act)

            menu.exec(global_pos)

        def _set_preview(self, clip_key: str | None) -> None:
            self.model.set_manual_preview(clip_key)
            if self.bubble_mode == "active":
                self._recompute_geometry()
            self.update()

        def _set_scale(self, val: float) -> None:
            self.scale = val
            self._recompute_geometry()
            self._emit_setting(scale=val)

        def _set_bubble_style(self, style: str) -> None:
            self.bubble_style = style
            self.update()
            self._emit_setting(bubbleStyle=style)

        def _set_bubble_scale(self, val: float) -> None:
            self.bubble_scale = val
            self._recompute_geometry()
            self._emit_setting(bubbleScale=val)

        def _set_bubble_mode(self, mode: str) -> None:
            self.bubble_mode = mode
            self._recompute_geometry()
            self._emit_setting(bubbleMode=mode)

        def _set_rare(self, val: float) -> None:
            self.rare_chance = val
            self.model.set_rare_chance(val)
            self._emit_setting(rareChance=val)

        def _toggle_sound(self, checked: bool) -> None:
            self.sound_enabled = bool(checked)
            self._emit_setting(soundEnabled=self.sound_enabled)

        def _toggle_usage(self, checked: bool) -> None:
            self.usage_enabled = bool(checked)
            self._recompute_geometry()
            self._emit_setting(usageEnabled=self.usage_enabled)

        def _toggle_reduced_motion(self, checked: bool) -> None:
            self.reduced_motion = bool(checked)
            self.update()
            self._emit_setting(reducedMotion=self.reduced_motion)

        def _user_close(self) -> None:
            save_layout({"x": self.x(), "y": self.y()})
            emit_reply("closed", reason="user-menu")
            QApplication.quit()

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(True)
    window = YayaPetWindow()
    window.show()

    bridge = ProtocolBridge()
    bridge.message_received.connect(window.handle_protocol_message)
    bridge.stdin_closed.connect(app.quit)

    def _reader() -> None:
        try:
            for raw in sys.stdin:
                line = raw.strip()
                if not line:
                    continue
                try:
                    bridge.message_received.emit(parse_message(line))
                except Exception:
                    continue
        finally:
            bridge.stdin_closed.emit()

    threading.Thread(target=_reader, daemon=True).start()
    emit_reply("ready", mode="visual", clips=sorted(window.model.clips.keys()))

    return app.exec()


def main() -> int:
    configure_stdio()
    parser = argparse.ArgumentParser(description="Yaya native desktop pet helper")
    parser.parse_args()
    assets_root = resolve_assets_root()
    return run_visual(assets_root)


if __name__ == "__main__":
    raise SystemExit(main())
