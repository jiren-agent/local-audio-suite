"""Backend registry and model / licence metadata.

The default ``synth`` backend is built into this package (no weights, no
network).  Optional neural backends are thin adapters around models whose
weights are released under a commercial-use licence (Apache-2.0 / MIT).
See README.md for the full model table and the excluded (non-commercial)
models.
"""

from __future__ import annotations

from dataclasses import dataclass

from .batch import BackendUnavailable
from .wavio import SAMPLE_RATE


@dataclass(frozen=True)
class ModelInfo:
    id: str
    kind: str
    name: str
    source: str
    license: str
    weights: str
    status: str
    notes: str = ""


MODELS = (
    ModelInfo(
        id="audiosuite.synth.formant-tts.v1",
        kind="tts",
        name="Built-in formant speech synthesizer",
        source="this repository (audiosuite/tts.py)",
        license="MIT",
        weights="none (algorithmic, no weights)",
        status="shipped, default",
        notes="speech-like robot voice; offline, deterministic; used for tests/CI",
    ),
    ModelInfo(
        id="audiosuite.synth.procedural-loop.v1",
        kind="music",
        name="Built-in procedural loop synthesizer",
        source="this repository (audiosuite/music.py)",
        license="MIT",
        weights="none (algorithmic, no weights)",
        status="shipped, default",
        notes="cyclic buffer render = seamless loop",
    ),
    ModelInfo(
        id="audiosuite.synth.procedural-sfx.v1",
        kind="sfx",
        name="Built-in procedural SFX synthesizer",
        source="this repository (audiosuite/sfx.py)",
        license="MIT",
        weights="none (algorithmic, no weights)",
        status="shipped, default",
    ),
    ModelInfo(
        id="kokoro-82m",
        kind="tts",
        name="Kokoro-82M (82M parameter TTS)",
        source="https://huggingface.co/hexgrad/Kokoro-82M",
        license="Apache-2.0",
        weights="Apache-2.0",
        status="optional adapter (`--backend kokoro`), needs torch + kokoro",
        notes="CPU-friendly; official voice packs; no voice cloning",
    ),
    ModelInfo(
        id="ace-step",
        kind="music",
        name="ACE-Step v1 3.5B (music generation)",
        source="https://huggingface.co/ACE-Step/ACE-Step-v1-3.5B",
        license="Apache-2.0 (v1) / MIT (ACE-Step 1.5)",
        weights="Apache-2.0",
        status="documented in README (not wired in this build)",
        notes="text -> music; GPU with <=4 GB VRAM for ACE-Step 1.5 per model card",
    ),
    ModelInfo(
        id="moss-soundeffect-v2.0",
        kind="sfx",
        name="MOSS-SoundEffect-v2.0 (text-to-audio, 1.3B DiT)",
        source="https://huggingface.co/OpenMOSS-Team/MOSS-SoundEffect-v2.0",
        license="Apache-2.0",
        weights="Apache-2.0",
        status="documented in README (not wired in this build)",
        notes="up to 30 s at 48 kHz",
    ),
)


def tts(text, voice, seed, backend, fs=SAMPLE_RATE):
    """Return (samples, model_id) for the requested TTS backend."""
    if backend in (None, "synth"):
        from . import tts as tts_synth

        return tts_synth.synthesize(text, seed=seed, voice=voice or "neutral", fs=fs), "audiosuite.synth.formant-tts.v1"
    if backend == "kokoro":
        return _kokoro(text, voice, fs), "kokoro-82m"
    raise BackendUnavailable(
        "unknown tts backend %r (available: synth, kokoro). "
        "See `python -m audiosuite models`." % backend
    )


def _kokoro(text, voice, fs=SAMPLE_RATE):
    """Optional Kokoro-82M adapter (Apache-2.0 weights).

    Written against the official quick start
    (https://github.com/hexgrad/kokoro).  It was NOT executed on the build
    machine (no torch / no model download there) - if the optional packages
    are missing the error below tells the user exactly what to install.
    """
    try:
        import numpy as np  # noqa: F401
        from kokoro import KPipeline
    except Exception as exc:  # pragma: no cover - optional dependency
        raise BackendUnavailable(
            "TTS backend 'kokoro' is not installed. Needs the optional "
            "packages 'torch' and 'kokoro' (pip install kokoro) plus the "
            "Apache-2.0 Kokoro-82M weights from "
            "https://huggingface.co/hexgrad/Kokoro-82M . "
            "The built-in offline synth backend needs nothing: --backend synth."
        ) from exc
    voice_name = voice if voice not in (None, "", "neutral", "low", "high") else "af_heart"
    pipe = KPipeline(lang_code="a")
    chunks = []
    for _gs, _ps, audio in pipe(text, voice=voice_name):
        chunks.append(np.asarray(audio, dtype="float32"))
    if not chunks:
        raise BackendUnavailable("kokoro returned no audio for this input")
    audio = np.concatenate(chunks)
    return [float(v) for v in audio]


def music(prompt, duration, seed, backend, fs=SAMPLE_RATE):
    if backend in (None, "synth"):
        from . import music as music_synth

        samples, _total = music_synth.synthesize(prompt, duration, seed=seed, fs=fs)
        return samples, "audiosuite.synth.procedural-loop.v1"
    raise BackendUnavailable(
        "unknown music backend %r (this build ships: synth). "
        "Neural options and their licences are listed in README.md." % backend
    )


def sfx(prompt, duration, seed, backend, fs=SAMPLE_RATE):
    if backend in (None, "synth"):
        from . import sfx as sfx_synth

        return sfx_synth.synthesize(prompt, duration=duration, seed=seed, fs=fs), "audiosuite.synth.procedural-sfx.v1"
    raise BackendUnavailable(
        "unknown sfx backend %r (this build ships: synth). "
        "Neural options and their licences are listed in README.md." % backend
    )
