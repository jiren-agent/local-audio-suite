"""Command line interface: one CLI for the TTS, music and SFX pipelines."""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from . import __version__, backends
from .batch import AudioSuiteError, BatchError, load_batch, validate_items
from .loudness import integrated_loudness, peak_dbfs, normalize
from .wavio import SAMPLE_RATE, read_wav, sha256_file, write_wav

AUDIO_LICENSE = "CC0-1.0 (generated audio) / MIT (pipeline code)"
MODEL_META = {
    "audiosuite.synth.formant-tts.v1": ("built-in (no weights)", "MIT"),
    "audiosuite.synth.procedural-loop.v1": ("built-in (no weights)", "MIT"),
    "audiosuite.synth.procedural-sfx.v1": ("built-in (no weights)", "MIT"),
    "kokoro-82m": ("https://huggingface.co/hexgrad/Kokoro-82M", "Apache-2.0"),
}


def _iso_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _round(v, n=3):
    if v is None:
        return None
    return round(float(v), n)


def _parse_args(argv):
    p = argparse.ArgumentParser(
        prog="python -m audiosuite",
        description="Local Audio Suite: offline TTS, loopable background music and SFX.",
    )
    p.add_argument("--version", action="version", version="local-audio-suite " + __version__)
    sub = p.add_subparsers(dest="command", required=True)

    for name, helptext in (
        ("tts", "text -> speech WAV"),
        ("music", "prompt -> loopable background-music WAV"),
        ("sfx", "prompt -> short SFX WAV"),
        ("run", "mixed batch (each item has its own kind)"),
    ):
        sp = sub.add_parser(name, help=helptext)
        sp.add_argument("--batch", required=True, help="batch file (.json or .csv)")
        sp.add_argument("--out-dir", default="out", help="output directory (default: out)")
        sp.add_argument("--manifest", default=None, help="manifest path (default: <out-dir>/manifest.json)")
        sp.add_argument("--lufs", type=float, default=-14.0, help="target loudness in LUFS (default: -14)")
        sp.add_argument("--seed", type=int, default=0, help="default seed for items without one")
        sp.add_argument("--backend", default=None, help="backend name (default: synth)")
        sp.add_argument("--quiet", action="store_true", help="only print errors")

    m = sub.add_parser("measure", help="print the integrated loudness (LUFS) of a WAV file")
    m.add_argument("file")

    sub.add_parser("models", help="list models, sources and licences")
    return p.parse_args(argv)


def _manifest_write(path, out_dir, entries, target_lufs):
    path = Path(path)
    existing = []
    if path.exists():
        try:
            old = json.loads(path.read_text(encoding="utf-8"))
            existing = old.get("entries", [])
        except Exception:
            existing = []
    doc = {
        "suite": "local-audio-suite",
        "version": __version__,
        "generated_at": _iso_now(),
        "target_lufs": target_lufs,
        "entries": existing + entries,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def _run(args):
    rows = load_batch(args.batch)
    default_kind = None if args.command == "run" else args.command
    items = validate_items(rows, default_kind=default_kind)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = Path(args.manifest) if args.manifest else out_dir / "manifest.json"

    entries = []
    for it in items:
        t0 = time.time()
        seed = it.seed if it.seed is not None else args.seed
        target = it.lufs if it.lufs is not None else args.lufs
        backend = args.backend or "synth"
        if it.kind == "tts":
            samples, model_id = backends.tts(it.text, it.voice, seed, backend, fs=SAMPLE_RATE)
            loopable = False
        elif it.kind == "music":
            samples, model_id = backends.music(it.prompt, it.duration, seed, backend, fs=SAMPLE_RATE)
            loopable = True
        else:
            samples, model_id = backends.sfx(it.prompt, it.duration, seed, backend, fs=SAMPLE_RATE)
            loopable = False

        normalized, before, after, gain_db = normalize(samples, SAMPLE_RATE, target_lufs=target)
        out_name = it.out or (it.id + ".wav")
        if not out_name.lower().endswith(".wav"):
            out_name += ".wav"
        out_path = out_dir / out_name
        write_wav(out_path, normalized, SAMPLE_RATE)
        duration_s = len(normalized) / float(SAMPLE_RATE)
        source, lic = MODEL_META.get(model_id, ("", "MIT"))
        entry = {
            "id": it.id,
            "kind": it.kind,
            "input": {"text": it.text} if it.kind == "tts" else {"prompt": it.prompt},
            "backend": backend,
            "model": model_id,
            "model_source": source,
            "model_license": lic,
            "seed": seed,
            "duration_seconds": _round(duration_s),
            "sample_rate": SAMPLE_RATE,
            "channels": 1,
            "target_lufs": target,
            "loudness_before_lufs": _round(before, 2),
            "loudness_after_lufs": _round(after, 2),
            "peak_dbfs_after": _round(peak_dbfs(normalized), 2),
            "gain_db": _round(gain_db, 2),
            "loopable": loopable,
            "output_file": str(out_path),
            "output_sha256": sha256_file(out_path),
            "license": AUDIO_LICENSE,
            "elapsed_seconds": _round(time.time() - t0, 2),
        }
        entries.append(entry)
        if not args.quiet:
            print(
                "ok  %-5s %-22s %6.2fs  %7.2f LUFS (before %s)  %s"
                % (
                    it.kind,
                    out_path.name,
                    duration_s,
                    after if after is not None else float("nan"),
                    ("%.2f" % before) if before is not None else "n/a",
                    model_id,
                )
            )

    mpath = _manifest_write(manifest_path, out_dir, entries, args.lufs)
    if not args.quiet:
        print("manifest: %s (%d entries)" % (mpath, len(entries)))
    return 0


def _measure(args):
    path = Path(args.file)
    if not path.exists():
        raise BatchError("file not found: %s" % args.file)
    rate, samples = read_wav(path)
    lufs = integrated_loudness(samples, rate)
    doc = {
        "file": str(path),
        "sample_rate": rate,
        "duration_seconds": round(len(samples) / float(rate), 3),
        "integrated_lufs": None if lufs is None else round(lufs, 2),
        "peak_dbfs": round(peak_dbfs(samples), 2),
    }
    print(json.dumps(doc, ensure_ascii=False))
    return 0


def _models(_args):
    print("%-34s %-5s %-10s %s" % ("model", "kind", "license", "status"))
    for m in backends.MODELS:
        print("%-34s %-5s %-10s %s" % (m.id, m.kind, m.license.split(" ")[0], m.status))
        print("    source: %s" % m.source)
        if m.notes:
            print("    notes : %s" % m.notes)
    return 0


def main(argv=None):
    args = _parse_args(sys.argv[1:] if argv is None else argv)
    try:
        if args.command in ("tts", "music", "sfx", "run"):
            return _run(args)
        if args.command == "measure":
            return _measure(args)
        if args.command == "models":
            return _models(args)
    except AudioSuiteError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    except ValueError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    return 0
