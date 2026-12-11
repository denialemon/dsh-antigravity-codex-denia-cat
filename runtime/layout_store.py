"""Persist and clamp Kuila desktop pet screen coordinates."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any


def default_layout_path() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
        return base / "dsh-Denia-cat" / "layout.json"
    return Path.home() / ".config" / "dsh-Denia-cat" / "layout.json"


def load_layout(path: Path | None = None) -> dict[str, Any]:
    target = path or default_layout_path()
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_layout(data: dict[str, Any], path: Path | None = None) -> None:
    target = path or default_layout_path()
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass
