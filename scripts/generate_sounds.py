#!/usr/bin/env python3
"""Generate soft original Kuila notification sounds (WAV, mono 44.1kHz 16-bit)."""

from __future__ import annotations

import math
import struct
import wave
from pathlib import Path

SAMPLE_RATE = 44_100


def _envelope(t: float, dur: float) -> float:
    attack = min(1.0, t / 0.012)
    release = min(1.0, max(0.0, dur - t) / 0.075)
    decay = math.exp(-2.8 * t / max(dur, 1e-4))
    return attack * release * decay


def _render(path: Path, notes: tuple[tuple[float, float, float], ...], duration: float, gain: float = 0.24) -> None:
    frames = bytearray()
    for i in range(round(SAMPLE_RATE * duration)):
        t = i / SAMPLE_RATE
        sample = 0.0
        for start, end, freq in notes:
            if start <= t < end:
                local = t - start
                nd = end - start
                phase = 2.0 * math.pi * freq * local
                voice = math.sin(phase) + 0.22 * math.sin(phase * 2.0)
                sample += gain * _envelope(local, nd) * voice
        frames.extend(struct.pack("<h", round(max(-1.0, min(1.0, sample)) * 32_767)))

    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(SAMPLE_RATE)
        out.writeframes(frames)


def main() -> int:
    out_dir = Path(__file__).resolve().parent.parent / "assets" / "sounds"
    # Cheerful ascending chime for task completion
    _render(out_dir / "success.wav", ((0.00, 0.20, 523.25), (0.11, 0.31, 659.25), (0.22, 0.44, 783.99)), 0.46)
    # Soft descending two-tone for errors
    _render(out_dir / "error.wav", ((0.00, 0.22, 392.00), (0.16, 0.40, 329.63)), 0.42)
    # Crisp attention double-ding for approval/waiting
    _render(out_dir / "approval.wav", ((0.00, 0.16, 880.00), (0.19, 0.44, 880.00), (0.19, 0.44, 1318.51)), 0.46)
    print(f"Generated 3 WAV sounds in {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
