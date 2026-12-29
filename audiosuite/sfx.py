"""Procedural short sound-effect synthesizer ("synth" backend).

Small named recipes triggered by keywords in the prompt (doorbell, whoosh,
coin, laser, explosion, click, jump, power-up, alarm), plus a deterministic
hash-based fallback so any prompt produces a renderable effect.  No model
weights are involved.

For neural SFX the CLI can be extended with a commercial-safe backend (see
README): MOSS-SoundEffect-v2.0 (Apache-2.0) or SFX-Forge-78M-DiT (MIT).
"""

from __future__ import annotations

import hashlib
import math
import random

SR = 24000


def _sine_swell(n, freq, fs, decay=5.0, harm=()):
    out = [0.0] * n
    w = 2.0 * math.pi * freq / fs
    for i in range(n):
        t = i / fs
        v = math.sin(w * i)
        for k, a in harm:
            v += a * math.sin(w * k * i)
        out[i] = v * math.exp(-t * decay)
    return out


def _freq_sweep(n, f0, f1, fs, decay=3.0, curve=1.0):
    out = [0.0] * n
    phase = 0.0
    for i in range(n):
        x = (i / max(1, n - 1)) ** curve
        f = f0 + (f1 - f0) * x
        phase += 2 * math.pi * f / fs
        out[i] = math.sin(phase) * math.exp(-i / fs * decay)
    return out


def _noise_env(n, rng, attack=0.01, decay=4.0, hp=False, fs=SR):
    out = [0.0] * n
    prev = 0.0
    for i in range(n):
        x = rng.uniform(-1, 1)
        if hp:
            out[i] = (x - prev)
            prev = x
        else:
            out[i] = x
    a = max(1, int(attack * fs))
    for i in range(n):
        env = min(1.0, i / a) * math.exp(-i / fs * decay)
        out[i] *= env
    return out


def _norm(x, peak=0.85):
    m = max((abs(v) for v in x), default=1.0) or 1.0
    return [v / m * peak for v in x]


def _mix(parts, total_n):
    out = [0.0] * total_n
    for offset, part in parts:
        for i, v in enumerate(part):
            j = offset + i
            if 0 <= j < total_n:
                out[j] += v
    return out


def synthesize(prompt="", duration=None, seed=0, fs=SR):
    """Render a short sound effect; returns float samples."""
    text = (prompt or "").lower()
    rng = random.Random(f"{seed}:sfx:{text}")
    dur = float(duration) if duration else 1.2
    dur = max(0.05, min(10.0, dur))
    n = int(dur * fs)

    def pick(*keys):
        return any(k in text for k in keys)

    if pick("doorbell", "door bell", "bell", "chime", "ding"):
        d1 = _sine_swell(int(0.9 * fs), 880.0, fs, decay=5.0, harm=((2, 0.4), (3, 0.2)))
        d2 = _sine_swell(int(0.9 * fs), 660.0, fs, decay=5.0, harm=((2, 0.4), (3, 0.2)))
        out = _mix([(0, d1), (int(0.38 * fs), d2)], n)
    elif pick("whoosh", "swoosh", "swish", "wind", "pass"):
        out = _noise_env(n, rng, attack=0.45 * dur, decay=2.5, hp=False, fs=fs)
        # rise then fall envelope
        for i in range(n):
            x = i / max(1, n - 1)
            out[i] *= math.sin(math.pi * x) ** 2
    elif pick("coin", "pickup", "pick up", "item", "reward"):
        p1 = _sine_swell(int(0.25 * fs), 988.0, fs, decay=18.0, harm=((2, 0.2),))
        p2 = _sine_swell(int(0.35 * fs), 1319.0, fs, decay=16.0, harm=((2, 0.2),))
        out = _mix([(0, p1), (int(0.07 * fs), p2)], n)
    elif pick("laser", "zap", "beam"):
        out = _freq_sweep(n, 1800.0, 180.0, fs, decay=6.0, curve=0.6)
    elif pick("explosion", "boom", "impact"):
        nz = _noise_env(n, rng, attack=0.005, decay=6.0, fs=fs)
        sub = _freq_sweep(n, 90.0, 35.0, fs, decay=7.0)
        out = [0.7 * a + 0.7 * b for a, b in zip(nz, sub)]
    elif pick("click", "tap", "press"):
        nn = min(n, int(0.04 * fs))
        out = _noise_env(nn, rng, attack=0.001, decay=90.0, hp=True, fs=fs)
        out = out + [0.0] * (n - nn)
    elif pick("jump", "hop"):
        out = _freq_sweep(n, 300.0, 900.0, fs, decay=8.0, curve=0.7)
    elif pick("power up", "powerup", "win", "success", "level up"):
        notes = [523.25, 659.25, 783.99, 1046.5]
        out = _mix([(int(i * 0.09 * fs), _sine_swell(int(0.28 * fs), f, fs, decay=12.0, harm=((2, 0.25),)))
                    for i, f in enumerate(notes)], n)
    elif pick("alarm", "alert", "siren"):
        beep = _sine_swell(int(0.22 * fs), 1000.0, fs, decay=2.0, harm=((2, 0.2),))
        gap = int(0.28 * fs)
        parts = []
        pos = 0
        while pos < n:
            parts.append((pos, beep))
            pos += gap
        out = _mix(parts, n)
    else:
        # deterministic fallback from the prompt hash / seed (sha256: stable across runs)
        digest = hashlib.sha256(text.encode("utf-8")).digest()
        base = 120.0 + (int.from_bytes(digest[:2], "big") % 600)
        tone = _freq_sweep(n, base, base * 0.5, fs, decay=4.0)
        nz = _noise_env(n, rng, attack=0.02, decay=5.0, fs=fs)
        out = [0.7 * a + 0.5 * b for a, b in zip(tone, nz)]

    out = out[:n] + [0.0] * max(0, n - len(out))
    return _norm(out, 0.85)
