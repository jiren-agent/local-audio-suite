"""WAV I/O helpers (standard library only).

All audio in this project is 16-bit PCM WAV, mono, 24 kHz unless noted.
"""

from __future__ import annotations

import hashlib
import wave
from array import array
from pathlib import Path

SAMPLE_RATE = 24000


def write_wav(path, samples, sample_rate=SAMPLE_RATE):
    """Write a mono sequence of floats in [-1.0, 1.0] as 16-bit PCM WAV."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = array("h")
    for s in samples:
        if s > 1.0:
            s = 1.0
        elif s < -1.0:
            s = -1.0
        data.append(int(round(s * 32767.0)))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(data.tobytes())
    return path


def read_wav(path):
    """Read a 16-bit PCM WAV -> (sample_rate, mono list[float] in [-1, 1])."""
    with wave.open(str(path), "rb") as w:
        n_channels = w.getnchannels()
        width = w.getsampwidth()
        rate = w.getframerate()
        raw = w.readframes(w.getnframes())
    if width != 2:
        raise ValueError("only 16-bit PCM WAV is supported")
    data = array("h")
    data.frombytes(raw)
    if n_channels > 1:
        data = data[0::n_channels]
    return rate, [v / 32768.0 for v in data]


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()
