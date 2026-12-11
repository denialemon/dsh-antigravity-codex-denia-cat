"""Pure animation state model for the Kuila native desktop pet helper.

Zero Qt dependencies so all state transitions, pulse expiry, dragging priority,
the configurable 20% lick_blink random state replacement, and the 15-20s idle
micro-animation trigger (idle_look / lick_blink) are 100% unit-testable.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Any

STATES = {"IDLE", "THINKING", "WORKING", "WAITING", "SUCCESS", "ERROR", "DISCONNECTED"}


@dataclass(frozen=True)
class Clip:
    name: str
    frames: tuple[str, ...]
    frame_ms: int
    loop: bool


def crossfade_duration(previous_clip: str, current_clip: str, drag_clip: str = "dragging") -> float | None:
    """Apply a brief 100 ms crossfade only when switching between non-drag clips."""
    if previous_clip == current_clip or previous_clip == drag_clip or current_clip == drag_clip:
        return None
    return 0.10


class AnimationModel:
    def __init__(
        self,
        manifest: dict[str, Any],
        *,
        rare_chance: float | None = None,
        rng: random.Random | None = None,
    ) -> None:
        self.clips: dict[str, Clip] = {
            name: Clip(
                name=name,
                frames=tuple(value["frames"]),
                frame_ms=max(16, int(value.get("frameMs", 42))),
                loop=bool(value.get("loop", True)),
            )
            for name, value in manifest["clips"].items()
        }
        self.state_map: dict[str, str] = dict(manifest["stateMap"])
        self.drag_clip: str = str(manifest.get("dragClip", "dragging"))

        rr = manifest.get("randomReplacement") or {}
        self.rare_clip: str | None = rr.get("clip")
        default_prob = float(rr.get("probability", 0.2)) if self.rare_clip else 0.0
        self.rare_chance: float = self._clamp_prob(default_prob if rare_chance is None else rare_chance)
        self.rare_target_states: set[str] = set(rr.get("targetStates", list(STATES)))
        self.rare_exclude_clips: set[str] = set(rr.get("excludeClips", [self.drag_clip]))
        self.rng: random.Random = rng if rng is not None else random.Random()

        # Idle micro-animations triggered randomly after idling for 15-20s
        raw_micro = manifest.get("idleMicroClips") or []
        self.idle_micro_clips: tuple[str, ...] = tuple(c for c in raw_micro if c in self.clips)
        interval = manifest.get("idleMicroIntervalMs") or [15000, 20000]
        lo = max(1000, int(interval[0])) if len(interval) >= 1 else 15000
        hi = max(lo, int(interval[1])) if len(interval) >= 2 else 20000
        self.idle_micro_min_ms: int = lo
        self.idle_micro_max_ms: int = hi

        self.base_state: str = "IDLE"
        self.base_clip_name: str = self.state_map["IDLE"]
        self.pulse_state: str | None = None
        self.pulse_clip_name: str | None = None
        self.pulse_deadline_ms: int | None = None
        self.idle_micro_clip_name: str | None = None
        self.idle_elapsed_ms: int = 0
        self.next_idle_micro_delay_ms: int = self._roll_idle_delay()
        self.dragging: bool = False
        self.manual_preview_clip: str | None = None

        self.active_clip_name: str = self.base_clip_name
        self.frame_index: int = 0
        self.frame_elapsed_ms: int = 0

    @staticmethod
    def _clamp_prob(value: float) -> float:
        try:
            v = float(value)
        except (TypeError, ValueError):
            return 0.2
        return min(1.0, max(0.0, v))

    def _roll_idle_delay(self) -> int:
        return self.rng.randint(self.idle_micro_min_ms, self.idle_micro_max_ms)

    def _reset_idle_timer(self) -> None:
        self.idle_elapsed_ms = 0
        self.next_idle_micro_delay_ms = self._roll_idle_delay()

    def set_rare_chance(self, probability: float) -> None:
        self.rare_chance = self._clamp_prob(probability)

    @property
    def active_clip(self) -> Clip:
        return self.clips[self.active_clip_name]

    @property
    def frame(self) -> str:
        return self.active_clip.frames[self.frame_index]

    def _choose_clip(self, state: str, *, allow_rare: bool = True) -> str:
        default_clip = self.state_map.get(state, self.state_map["IDLE"])
        if (
            allow_rare
            and self.rare_clip
            and self.rare_clip in self.clips
            and self.rare_chance > 0.0
            and state in self.rare_target_states
            and default_clip not in self.rare_exclude_clips
            and self.rng.random() < self.rare_chance
        ):
            return self.rare_clip
        return default_clip

    def _desired_clip_name(self) -> str:
        if self.dragging and self.drag_clip in self.clips:
            return self.drag_clip
        if self.manual_preview_clip and self.manual_preview_clip in self.clips:
            return self.manual_preview_clip
        if self.pulse_clip_name and self.pulse_clip_name in self.clips:
            return self.pulse_clip_name
        if self.idle_micro_clip_name and self.idle_micro_clip_name in self.clips:
            return self.idle_micro_clip_name
        return self.base_clip_name

    def _activate(self, clip_name: str, *, restart: bool = False) -> None:
        if clip_name not in self.clips:
            return
        if clip_name != self.active_clip_name or restart:
            self.active_clip_name = clip_name
            self.frame_index = 0
            self.frame_elapsed_ms = 0

    def apply_state(self, state: str) -> str:
        if state not in STATES:
            return self.active_clip_name
        state_changed = state != self.base_state
        self.base_state = state
        if state_changed:
            self.base_clip_name = self._choose_clip(state, allow_rare=True)
            self.idle_micro_clip_name = None
            self._reset_idle_timer()
        # Any non-idle DSH activity immediately cancels pulses and idle micro-animations.
        if state != "IDLE":
            self.pulse_state = None
            self.pulse_clip_name = None
            self.pulse_deadline_ms = None
            self.idle_micro_clip_name = None
        self._activate(self._desired_clip_name())
        return self.active_clip_name

    def apply_pulse(
        self,
        state: str,
        ttl_ms: int,
        now_ms: int,
        resume_state: str | None = None,
    ) -> str:
        if state not in STATES or ttl_ms <= 0:
            return self.active_clip_name
        if resume_state in STATES:
            resume_changed = resume_state != self.base_state
            self.base_state = resume_state
            if resume_changed:
                self.base_clip_name = self._choose_clip(resume_state, allow_rare=True)
        self.idle_micro_clip_name = None
        self._reset_idle_timer()
        chosen = self._choose_clip(state, allow_rare=True)
        clip = self.clips[chosen]
        min_play_ms = len(clip.frames) * clip.frame_ms if not clip.loop else max(ttl_ms, 2500)
        self.pulse_state = state
        self.pulse_clip_name = chosen
        self.pulse_deadline_ms = now_ms + max(ttl_ms, min_play_ms)
        self._activate(self._desired_clip_name(), restart=True)
        return self.active_clip_name

    def start_drag(self) -> str:
        self.dragging = True
        self.idle_micro_clip_name = None
        self._reset_idle_timer()
        self._activate(self._desired_clip_name())
        return self.active_clip_name

    def end_drag(self) -> str:
        self.dragging = False
        self._activate(self._desired_clip_name())
        return self.active_clip_name

    def set_manual_preview(self, clip_name: str | None) -> str:
        if clip_name is None or clip_name not in self.clips:
            self.manual_preview_clip = None
        else:
            self.manual_preview_clip = clip_name
            self.idle_micro_clip_name = None
        self._activate(self._desired_clip_name(), restart=True)
        return self.active_clip_name

    def tick(self, delta_ms: int, now_ms: int, *, reduced_motion: bool = False) -> bool:
        """Advance playback by delta_ms. Returns True if frame or clip changed."""
        prev_clip = self.active_clip_name
        prev_frame = self.frame_index
        dt = max(0, int(delta_ms))

        if self.pulse_deadline_ms is not None and now_ms >= self.pulse_deadline_ms:
            self.pulse_state = None
            self.pulse_clip_name = None
            self.pulse_deadline_ms = None
            self._reset_idle_timer()
            self._activate(self._desired_clip_name())

        if reduced_motion:
            self.idle_micro_clip_name = None
            self.frame_index = 0
            self.frame_elapsed_ms = 0
            self._activate(self._desired_clip_name())
            return self.active_clip_name != prev_clip or self.frame_index != prev_frame

        # Trigger idle micro-animation (idle_look / lick_blink) after 15-20s in IDLE
        can_trigger_idle_micro = (
            bool(self.idle_micro_clips)
            and self.base_state == "IDLE"
            and not self.dragging
            and self.manual_preview_clip is None
            and self.pulse_clip_name is None
            and self.idle_micro_clip_name is None
        )
        if can_trigger_idle_micro:
            self.idle_elapsed_ms += dt
            if self.idle_elapsed_ms >= self.next_idle_micro_delay_ms:
                self.idle_micro_clip_name = self.rng.choice(self.idle_micro_clips)
                self._activate(self._desired_clip_name(), restart=True)
                return self.active_clip_name != prev_clip or self.frame_index != prev_frame

        clip = self.active_clip
        self.frame_elapsed_ms += dt
        while self.frame_elapsed_ms >= clip.frame_ms:
            self.frame_elapsed_ms -= clip.frame_ms
            if self.frame_index + 1 < len(clip.frames):
                self.frame_index += 1
            elif self.idle_micro_clip_name is not None and self.active_clip_name == self.idle_micro_clip_name:
                # Completed one full cycle of the idle micro-animation -> return smoothly to idle
                self.idle_micro_clip_name = None
                self._reset_idle_timer()
                self._activate(self._desired_clip_name(), restart=True)
                break
            elif clip.loop:
                self.frame_index = 0
            else:
                self.frame_index = len(clip.frames) - 1
                self.frame_elapsed_ms = 0
                break

        return self.active_clip_name != prev_clip or self.frame_index != prev_frame
