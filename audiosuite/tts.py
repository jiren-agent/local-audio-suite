"""Offline formant speech synthesizer ("synth" backend for text -> speech).

This is NOT a neural TTS model: no weights are downloaded or shipped.  It is
a small deterministic formant synthesizer (glottal pulse train + two
resonators per vowel, noise bursts for consonants) that turns text into
speech-like audio.  It exists so the pipeline, tests and CI run fully
offline without downloading large weights.

For production-quality voiceover the same CLI accepts ``--backend kokoro``
(Kokoro-82M, Apache-2.0 weights) - see README.
"""

from __future__ import annotations

import math
import random

SR = 24000

_VOWEL_FORMANTS = {
    "a": (730.0, 1090.0),
    "e": (530.0, 1840.0),
    "i": (270.0, 2290.0),
    "o": (570.0, 840.0),
    "u": (300.0, 870.0),
    "y": (440.0, 1900.0),
}
_VOWELS = set("aeiouy")
_PLOSIVE = set("ptkbdgqcx")
_FRICATIVE = set("fshzvj")
_SONORANT = set("mnlrw")

_VOICE_F0 = {"neutral": 165.0, "low": 110.0, "high": 215.0}


def _envelope(n, attack, release):
    env = [1.0] * n
    a = min(max(1, int(attack)), max(1, n // 2))
    r = min(max(1, int(release)), max(1, n // 2))
    for i in range(a):
        env[i] = 0.5 - 0.5 * math.cos(math.pi * i / a)
    for i in range(r):
        env[n - 1 - i] *= 0.5 - 0.5 * math.cos(math.pi * i / r)
    return env


def _resonator(x, freq, bw, fs):
    """Two-pole resonator (Klatt style)."""
    r = math.exp(-math.pi * bw / fs)
    c = 2.0 * math.cos(2.0 * math.pi * freq / fs)
    y = [0.0] * len(x)
    y1 = y2 = 0.0
    for i, xi in enumerate(x):
        yi = xi + c * y1 - (r * r) * y2
        y2 = y1
        y1 = yi
        y[i] = yi
    return y


def _voiced_vowel(vowel, dur, f0a, f0b, fs):
    n = max(1, int(dur * fs))
    src = [0.0] * n
    phase = 0.0
    for i in range(n):
        phase += (f0a + (f0b - f0a) * i / n) / fs
        if phase >= 1.0:
            phase -= 1.0
            src[i] = 1.0  # impulse: glottal excitation
    f1, f2 = _VOWEL_FORMANTS.get(vowel, _VOWEL_FORMANTS["e"])
    r1 = _resonator(src, f1, 90.0, fs)
    r2 = _resonator(src, f2, 110.0, fs)
    out = [0.7 * r1[i] + 0.35 * r2[i] for i in range(n)]
    env = _envelope(n, 0.012 * fs, 0.030 * fs)
    m = max((abs(v) for v in out), default=1e-9) or 1e-9
    return [out[i] / m * 0.65 * env[i] for i in range(n)]


def _consonant(ch, dur, fs, rng):
    n = max(1, int(dur * fs))
    if ch in _PLOSIVE:
        burst = [rng.uniform(-1.0, 1.0) for _ in range(n)]
        env = _envelope(n, 0.002 * fs, 0.010 * fs)
        m = max((abs(v) for v in burst), default=1.0) or 1.0
        return [b / m * 0.35 * e for b, e in zip(burst, env)]
    # fricatives: high-passed noise
    noise = [rng.uniform(-1.0, 1.0) for _ in range(n)]
    hp = [noise[0]] + [noise[i] - 0.95 * noise[i - 1] for i in range(1, n)]
    env = _envelope(n, 0.010 * fs, 0.020 * fs)
    m = max((abs(v) for v in hp), default=1.0) or 1.0
    return [v / m * 0.28 * e for v, e in zip(hp, env)]


def _tokens(text):
    """Text -> list of (kind, value): ('v', vowel) ('c', char) ('gap', seconds)."""
    toks = []
    for raw_word in text.split():
        word = "".join(ch for ch in raw_word.lower() if ch.isalpha())
        punct = any(ch in ",.;:!?" for ch in raw_word)
        if not word:
            toks.append(("gap", 0.24))
            continue
        has_vowel = False
        for ch in word:
            if ch in _VOWELS:
                toks.append(("v", ch))
                has_vowel = True
            elif ch in _PLOSIVE or ch in _FRICATIVE or ch in _SONORANT:
                toks.append(("c", ch))
            # anything else (digits, apostrophes) is skipped
        if not has_vowel:
            toks.append(("v", "e"))
        toks.append(("gap", 0.24 if punct else 0.065))
    return toks


def synthesize(text, seed=0, voice="neutral", fs=SR):
    """Render text as speech-like mono float samples (24 kHz by default)."""
    text = " ".join((text or "").split())
    if not text:
        raise ValueError("tts: 'text' must be a non-empty string")
    rng = random.Random(f"{seed}:tts:{text}")
    base = _VOICE_F0.get(voice, _VOICE_F0["neutral"]) * (0.97 + 0.06 * rng.random())
    toks = _tokens(text)
    n_tok = max(1, len(toks))
    out = []
    for idx, (kind, val) in enumerate(toks):
        progress = idx / n_tok
        f0 = base * (1.0 - 0.12 * progress)
        if kind == "v":
            out.extend(_voiced_vowel(val, 0.115, f0, f0 * 0.97, fs))
        elif kind == "c":
            if val in _SONORANT:
                seg = _voiced_vowel("o" if val in "lr" else "e", 0.060, f0, f0, fs)
                out.extend([v * 0.5 for v in seg])
            else:
                out.extend(_consonant(val, 0.050, fs, rng))
        else:
            out.extend([0.0] * int(val * fs))
    return out
