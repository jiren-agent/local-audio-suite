"""Procedural, loopable background-music synthesizer ("synth" backend).

The prompt is read for a few style words (fast / slow / dark / happy) that
pick the tempo, mode and arrangement; the seed picks key, progression and
small variations.  Events are written into a cyclic buffer (indices wrap
around the end), so the rendered file is exactly periodic: the last sample
continues into the first with no seam - it can be looped forever.

For production music the same CLI accepts neural backends (see README):
ACE-Step (Apache-2.0 / MIT weights) is the recommended commercial-safe one.
"""

from __future__ import annotations

import math
import random

SR = 24000


def _midi_hz(note):
    return 440.0 * 2.0 ** ((note - 69) / 12.0)


def _add(buf, start, wave):
    n = len(buf)
    for i, v in enumerate(wave):
        buf[(start + i) % n] += v


def _decay_env(n, attack_s, decay_s, fs):
    env = [0.0] * n
    a = max(1, int(attack_s * fs))
    d = max(1.0, decay_s * fs)
    for i in range(n):
        if i < a:
            env[i] = i / a
        else:
            env[i] = math.exp(-(i - a) / d)
    return env


def _tone(freq, dur, fs, decay=0.25, partials=(1.0, 0.35, 0.12)):
    n = max(1, int(dur * fs))
    env = _decay_env(n, 0.004, decay, fs)
    out = [0.0] * n
    for k, amp in enumerate(partials, start=1):
        w = 2.0 * math.pi * freq * k / fs
        for i in range(n):
            out[i] += amp * math.sin(w * i) * env[i]
    m = max((abs(v) for v in out), default=1.0) or 1.0
    return [v / m for v in out]


def _pad(freq, dur, fs):
    n = max(1, int(dur * fs))
    w = 2.0 * math.pi * freq / fs
    a = max(1, int(0.35 * fs))
    r = max(1, int(0.35 * fs))
    out = []
    det = 1.0 + 1.5 / freq  # slight detune shimmer
    for i in range(n):
        v = math.sin(w * i) + 0.30 * math.sin(2 * w * i) + 0.5 * math.sin(w * det * i)
        env = min(1.0, i / a, (n - 1 - i) / r) if i < a or i > n - 1 - r else 1.0
        out.append(v * max(0.0, env))
    m = max((abs(x) for x in out), default=1.0) or 1.0
    return [x / m for x in out]


def _kick(fs):
    n = int(0.16 * fs)
    out = [0.0] * n
    phase = 0.0
    for i in range(n):
        t = i / fs
        f = 45.0 + 90.0 * math.exp(-t * 30.0)
        phase += 2 * math.pi * f / fs
        out[i] = math.sin(phase) * math.exp(-t * 18.0)
    return out


def _snare(fs, rng):
    n = int(0.12 * fs)
    out = [0.0] * n
    for i in range(n):
        t = i / fs
        out[i] = (rng.uniform(-1, 1) * 0.8 + 0.3 * math.sin(2 * math.pi * 180 * t)) * math.exp(-t * 30.0)
    return [v * 0.7 for v in out]


def _hat(fs, rng):
    n = int(0.035 * fs)
    out = [0.0] * n
    prev = 0.0
    for i in range(n):
        x = rng.uniform(-1, 1)
        out[i] = (x - prev) * math.exp(-i / fs * 110.0) * 0.5
        prev = x
    return out


def synthesize(prompt="", duration=20.0, seed=0, fs=SR):
    """Render a seamless loop of at least ``duration`` seconds.

    Returns (samples, actual_duration_seconds).  The actual duration is a
    whole number of bars, so loops stay in musical time.
    """
    rng = random.Random(f"{seed}:music:{prompt}")
    text = (prompt or "").lower()
    fast = any(k in text for k in ("fast", "energetic", "upbeat", "dance", "rock", "driving", "action"))
    slow = any(k in text for k in ("slow", "calm", "ambient", "chill", "soft", "sleep", "gentle", "lofi", "lo-fi"))
    dark = any(k in text for k in ("dark", "sad", "minor", "tense", "mystery", "moody", "suspense"))
    if fast:
        bpm = rng.choice([104, 112, 120, 128])
    elif slow:
        bpm = rng.choice([72, 78, 84, 90])
    else:
        bpm = rng.choice([90, 96, 104, 112])

    scale = [0, 2, 3, 5, 7, 8, 10] if dark else [0, 2, 4, 5, 7, 9, 11]
    root = rng.randint(45, 53)
    prog = [0, 5, 2, 6] if dark else [0, 4, 5, 3]

    bar_s = 4.0 * 60.0 / bpm
    bars = max(2, int(round(float(duration) / bar_s)))
    total = bars * bar_s
    n = int(round(total * fs))
    buf = [0.0] * n

    def triad(deg):
        tones = []
        for k in (0, 2, 4):
            idx = deg + k
            octave, pos = divmod(idx, 7)
            tones.append(root + scale[pos] + 12 * octave)
        return tones

    drums = not slow
    for bar in range(bars):
        chord = triad(prog[bar % len(prog)])
        t0 = int(round(bar * bar_s * fs))
        # pad: chord an octave up, full bar (wraps into next bar via cyclic buffer)
        for note in chord:
            p = _pad(_midi_hz(note + 12), bar_s, fs)
            _add(buf, t0, [v * 0.16 for v in p])
        # bass: beats 1 and 3, root an octave down
        for beat in (0, 2):
            b = _tone(_midi_hz(chord[0] - 12), 0.45, fs, decay=0.35, partials=(1.0, 0.2))
            _add(buf, t0 + int(beat * 60.0 / bpm * fs), [v * 0.42 for v in b])
        # arpeggio: eighth notes through the chord
        if not slow or rng.random() < 0.7:
            seq = [chord[0], chord[1], chord[2], chord[1], chord[0] + 12, chord[2], chord[1], chord[2]]
            step = 60.0 / bpm / 2.0
            for i in range(8):
                note = seq[i % len(seq)]
                a = _tone(_midi_hz(note + 12), 0.22, fs, decay=0.16, partials=(1.0, 0.25))
                _add(buf, t0 + int(i * step * fs), [v * 0.20 for v in a])
        if drums:
            beat_s = 60.0 / bpm
            for beat in range(4):
                pos = t0 + int(beat * beat_s * fs)
                if beat in (0, 2):
                    _add(buf, pos, [v * 0.55 for v in _kick(fs)])
                if beat in (1, 3):
                    _add(buf, pos, [v * 0.30 for v in _snare(fs, rng)])
            for i in range(8):
                _add(buf, t0 + int(i * beat_s / 2.0 * fs), [v * 0.10 for v in _hat(fs, rng)])

    return buf, total
