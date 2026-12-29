"""Loudness (BS.1770) tests."""

from __future__ import annotations

import math
import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from audiosuite.loudness import integrated_loudness, normalize, peak_dbfs  # noqa: E402

FS = 24000


def sine(freq, seconds, amp, fs=FS):
    n = int(seconds * fs)
    w = 2 * math.pi * freq / fs
    return [amp * math.sin(w * i) for i in range(n)]


def noise(seconds, amp, fs=FS, seed=1):
    rng = random.Random(seed)
    return [amp * rng.uniform(-1, 1) for _ in range(int(seconds * fs))]


class LoudnessTests(unittest.TestCase):
    def test_sine_baseline(self):
        # A 997 Hz sine at amplitude 1.0 (mono) measures about -3.1 LUFS with
        # the BS.1770 K-weighting (mean square 0.5 plus ~+0.6 dB filter gain).
        l = integrated_loudness(sine(997, 2.0, 1.0), FS)
        self.assertIsNotNone(l)
        self.assertAlmostEqual(l, -3.07, delta=0.35)

    def test_normalize_sine_to_minus_14(self):
        x = sine(997, 2.0, 0.05)
        out, before, after, gain_db = normalize(x, FS, target_lufs=-14.0)
        self.assertIsNotNone(before)
        self.assertIsNotNone(after)
        self.assertAlmostEqual(after, -14.0, delta=0.15)
        self.assertGreater(gain_db, 0)
        # measure independently on the result
        self.assertAlmostEqual(integrated_loudness(out, FS), -14.0, delta=0.15)

    def test_normalize_noise_to_custom_target(self):
        x = noise(2.0, 0.02, seed=3)
        out, before, after, _ = normalize(x, FS, target_lufs=-20.0)
        self.assertAlmostEqual(after, -20.0, delta=0.2)
        self.assertLessEqual(peak_dbfs(out), -1.0 + 0.05)

    def test_silence_returns_none(self):
        x = [0.0] * (FS // 2)
        self.assertIsNone(integrated_loudness(x, FS))
        out, before, after, gain = normalize(x, FS)
        self.assertIsNone(before)
        self.assertIsNone(after)
        self.assertEqual(gain, 0.0)

    def test_absolute_gate_drops_quiet_tail(self):
        # 1 s loud tone + 2 s of near-silence: the quiet part must be gated out,
        # so the result should be close to the loud-tone reading.
        loud = sine(997, 1.0, 0.1)
        quiet = sine(997, 2.0, 0.00005)
        both = integrated_loudness(loud + quiet, FS)
        one = integrated_loudness(loud, FS)
        self.assertIsNotNone(both)
        # overlapping boundary blocks lower the result a little, nothing more
        self.assertAlmostEqual(both, one, delta=1.0)

    def test_peak_ceiling_respected(self):
        # a sine plus spikes: the gain must not leave peaks above -1 dBFS
        x = sine(440, 2.0, 0.25)
        for i in range(2000, len(x), 12000):
            x[i] = 0.99
        out, before, after, _ = normalize(x, FS, target_lufs=-14.0)
        self.assertLessEqual(max(abs(v) for v in out), 10 ** (-1.0 / 20.0) + 0.05)
        self.assertAlmostEqual(after, -14.0, delta=1.0)


if __name__ == "__main__":
    unittest.main()
