"""Synth backend tests: determinism, lengths, loop seam."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from audiosuite import music, sfx, tts  # noqa: E402


class TtsTests(unittest.TestCase):
    def test_deterministic(self):
        a = tts.synthesize("hello world", seed=5)
        b = tts.synthesize("hello world", seed=5)
        self.assertEqual(a, b)
        c = tts.synthesize("hello world", seed=6)
        self.assertNotEqual(a, c)

    def test_length_grows_with_text(self):
        short = tts.synthesize("hi", seed=1)
        long = tts.synthesize("this is a much longer sentence to speak aloud", seed=1)
        self.assertGreater(len(long), len(short) * 3)

    def test_nonzero_signal(self):
        x = tts.synthesize("audio test", seed=2)
        self.assertGreater(max(abs(v) for v in x), 0.1)

    def test_empty_text_raises(self):
        with self.assertRaises(ValueError):
            tts.synthesize("   ", seed=1)


class MusicTests(unittest.TestCase):
    def test_loop_length_is_whole_bars(self):
        samples, total = music.synthesize("calm loop", duration=4.5, seed=3)
        self.assertAlmostEqual(len(samples) / 24000.0, total, places=2)
        self.assertGreaterEqual(total, 4.5)

    def test_loop_seam_is_continuous(self):
        samples, _ = music.synthesize("calm loop", duration=3.0, seed=3)
        self.assertGreater(max(abs(v) for v in samples), 0.05)
        # the buffer is cyclic: boundary step should look like a normal step
        step = abs(samples[0] - samples[-1])
        typical = sorted(abs(samples[i] - samples[i - 1]) for i in range(1, len(samples)))[
            int(0.999 * (len(samples) - 1))
        ]
        self.assertLessEqual(step, typical * 1.5 + 1e-9)

    def test_deterministic(self):
        a, _ = music.synthesize("dark 100 bpm", duration=3.0, seed=9)
        b, _ = music.synthesize("dark 100 bpm", duration=3.0, seed=9)
        self.assertEqual(a, b)

    def test_prompt_changes_render(self):
        a, _ = music.synthesize("calm loop", duration=3.0, seed=9)
        b, _ = music.synthesize("fast energetic drive", duration=3.0, seed=9)
        self.assertNotEqual(a, b)


class SfxTests(unittest.TestCase):
    def test_known_recipes_and_fallback(self):
        for prompt in ("doorbell ding dong", "quick whoosh", "coin pickup", "laser zap", "explosion", "mystery sound"):
            x = sfx.synthesize(prompt, duration=0.6, seed=1)
            self.assertEqual(len(x), int(0.6 * 24000))
            self.assertGreater(max(abs(v) for v in x), 0.05, prompt)

    def test_deterministic(self):
        a = sfx.synthesize("doorbell", duration=0.5, seed=4)
        b = sfx.synthesize("doorbell", duration=0.5, seed=4)
        self.assertEqual(a, b)

    def test_duration_clamped(self):
        x = sfx.synthesize("click", duration=0.001, seed=1)
        self.assertEqual(len(x), int(0.05 * 24000))


if __name__ == "__main__":
    unittest.main()
