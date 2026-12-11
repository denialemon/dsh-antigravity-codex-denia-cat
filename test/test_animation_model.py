import json
import random
import unittest
from pathlib import Path

from runtime.animation_model import AnimationModel

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = json.loads((ROOT / "assets" / "pet-manifest.json").read_text(encoding="utf-8"))


class AnimationModelTest(unittest.TestCase):
    def test_loads_all_9_clips_and_defaults(self):
        model = AnimationModel(MANIFEST, rng=random.Random(42))
        self.assertEqual(
            sorted(model.clips.keys()),
            ["done", "dragging", "error", "idle", "idle_look", "lick_blink", "thinking", "waiting", "working"],
        )
        self.assertEqual(len(model.clips["idle"].frames), 54)
        self.assertEqual(len(model.clips["idle_look"].frames), 155)
        self.assertEqual(len(model.clips["lick_blink"].frames), 90)
        self.assertAlmostEqual(model.rare_chance, 0.2)
        self.assertEqual(model.idle_micro_clips, ("idle_look", "lick_blink"))
        self.assertEqual((model.idle_micro_min_ms, model.idle_micro_max_ms), (15000, 20000))

    def test_20_percent_replacement_rate_across_states(self):
        model = AnimationModel(MANIFEST, rng=random.Random(12345))
        hits = 0
        trials = 2000
        states = ["THINKING", "WORKING", "WAITING", "ERROR", "IDLE"]
        for i in range(trials):
            st = states[i % len(states)]
            clip = model.apply_state(st)
            if clip == "lick_blink":
                hits += 1
        rate = hits / trials
        self.assertGreater(rate, 0.17)
        self.assertLess(rate, 0.23)

    def test_idle_micro_triggers_between_15_and_20_seconds_and_returns(self):
        model = AnimationModel(MANIFEST, rare_chance=0.0, rng=random.Random(99))
        self.assertEqual(model.active_clip_name, "idle")
        self.assertGreaterEqual(model.next_idle_micro_delay_ms, 15000)
        self.assertLessEqual(model.next_idle_micro_delay_ms, 20000)

        # Advance 14.9 seconds -> must still be on idle
        now = 0
        for _ in range(149):
            now += 100
            model.tick(100, now)
        self.assertEqual(model.active_clip_name, "idle")

        # Advance up to 20.5 seconds -> must trigger idle_look or lick_blink
        triggered = None
        for _ in range(60):
            now += 100
            model.tick(100, now)
            if model.active_clip_name != "idle":
                triggered = model.active_clip_name
                break
        self.assertIn(triggered, {"idle_look", "lick_blink"})

        # Advance through one full cycle -> must return cleanly to idle
        clip_dur = len(model.clips[triggered].frames) * model.clips[triggered].frame_ms + 200
        steps = clip_dur // 42 + 2
        for _ in range(steps):
            now += 42
            model.tick(42, now)
        self.assertEqual(model.active_clip_name, "idle")

    def test_active_state_immediately_interrupts_idle_micro(self):
        model = AnimationModel(MANIFEST, rare_chance=0.0, rng=random.Random(99))
        now = 0
        for _ in range(210):
            now += 100
            model.tick(100, now)
            if model.active_clip_name in {"idle_look", "lick_blink"}:
                break
        self.assertIn(model.active_clip_name, {"idle_look", "lick_blink"})
        # New DSH task interrupts immediately
        self.assertEqual(model.apply_state("WORKING"), "working")

    def test_same_state_does_not_reroll_mid_animation(self):
        model = AnimationModel(MANIFEST, rare_chance=0.5, rng=random.Random(7))
        first = model.apply_state("THINKING")
        for _ in range(50):
            self.assertEqual(model.apply_state("THINKING"), first)

    def test_dragging_never_replaced_by_rare_clip(self):
        model = AnimationModel(MANIFEST, rare_chance=1.0, rng=random.Random(1))
        self.assertEqual(model.apply_state("WORKING"), "lick_blink")
        self.assertEqual(model.start_drag(), "dragging")
        self.assertEqual(model.end_drag(), "lick_blink")

    def test_pulse_plays_and_returns_to_resume_state(self):
        model = AnimationModel(MANIFEST, rare_chance=0.0, rng=random.Random(1))
        self.assertEqual(model.apply_pulse("SUCCESS", ttl_ms=3000, now_ms=1000, resume_state="IDLE"), "done")
        model.tick(42, now_ms=2000)
        self.assertEqual(model.active_clip_name, "done")
        model.tick(42, now_ms=8000)
        self.assertEqual(model.active_clip_name, "idle")


if __name__ == "__main__":
    unittest.main()
