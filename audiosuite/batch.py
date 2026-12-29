"""Batch input parsing (JSON or CSV) and validation."""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass, field
from pathlib import Path

KINDS = ("tts", "music", "sfx")
MUSIC_DEFAULT_DURATION = 20.0
SFX_DEFAULT_DURATION = 1.2


class AudioSuiteError(Exception):
    """Base class for expected, user-facing errors (exit code 2)."""


class BatchError(AudioSuiteError):
    """Bad batch file / bad item."""


class BackendUnavailable(AudioSuiteError):
    """A requested model or backend is not installed."""


@dataclass
class Item:
    id: str
    kind: str
    text: str | None = None
    prompt: str | None = None
    duration: float | None = None
    seed: int | None = None
    voice: str | None = None
    out: str | None = None
    lufs: float | None = None
    extra: dict = field(default_factory=dict)


def _none(v):
    if v is None:
        return None
    if isinstance(v, str) and not v.strip():
        return None
    return v


def load_batch(path):
    """Read a batch file (JSON or CSV) -> list of raw dict rows."""
    p = Path(path)
    if not p.exists():
        raise BatchError("batch file not found: %s" % path)
    suffix = p.suffix.lower()
    text = p.read_text(encoding="utf-8")
    if suffix == ".csv":
        try:
            rows = list(csv.DictReader(text.splitlines()))
        except Exception as exc:
            raise BatchError("cannot parse CSV %s: %s" % (path, exc)) from exc
        if not rows:
            raise BatchError("CSV batch %s has no data rows" % path)
        cleaned = []
        for r in rows:
            row = {}
            for k, v in r.items():
                if k is None:  # extra cells beyond the header: ignore
                    continue
                if isinstance(v, list):
                    v = ",".join(v)
                row[k] = _none((v if v is not None else "").strip())
            cleaned.append(row)
        return cleaned
    try:
        data = json.loads(text)
    except Exception as exc:
        raise BatchError("cannot parse JSON %s: %s" % (path, exc)) from exc
    if isinstance(data, dict) and "items" in data:
        data = data["items"]
    elif isinstance(data, dict):
        data = [data]
    if not isinstance(data, list) or not data:
        raise BatchError("JSON batch %s must be a non-empty list (or {\"items\": [...]})" % path)
    out = []
    for row in data:
        if not isinstance(row, dict):
            raise BatchError("JSON batch %s: each item must be an object" % path)
        out.append({k: _none(v) for k, v in row.items()})
    return out


def _as_float(value, where, name):
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise BatchError("%s: field %r must be a number, got %r" % (where, name, value)) from exc


def _as_int(value, where, name):
    if isinstance(value, bool):
        raise BatchError("%s: field %r must be an integer, got %r" % (where, name, value))
    try:
        return int(str(value).strip())
    except (TypeError, ValueError) as exc:
        raise BatchError("%s: field %r must be an integer, got %r" % (where, name, value)) from exc


def validate_items(rows, default_kind=None):
    """Raw rows -> validated list[Item].  Raises BatchError with a clear path."""
    items = []
    for i, row in enumerate(rows):
        where = "item %d" % (i + 1)
        kind = _none(row.get("kind")) or default_kind
        if kind not in KINDS:
            raise BatchError(
                "%s: 'kind' must be one of %s (got %r)" % (where, "/".join(KINDS), row.get("kind"))
            )
        item_id = _none(row.get("id")) or "%s-%02d" % (kind, i + 1)
        if not isinstance(item_id, str):
            item_id = str(item_id)
        it = Item(id=item_id, kind=kind)

        if kind == "tts":
            text = row.get("text")
            if not isinstance(text, str) or not text.strip():
                raise BatchError("%s (%s): tts item needs a non-empty 'text' field" % (where, item_id))
            it.text = text.strip()
            voice = _none(row.get("voice"))
            it.voice = str(voice) if voice is not None else None
        else:
            prompt = row.get("prompt")
            if prompt is None and kind == "sfx":
                prompt = row.get("text")
            if not isinstance(prompt, str) or not prompt.strip():
                raise BatchError("%s (%s): %s item needs a non-empty 'prompt' field" % (where, item_id, kind))
            it.prompt = prompt.strip()

        if row.get("duration") is not None:
            dur = _as_float(row.get("duration"), where, "duration")
            low, high = (2.0, 300.0) if kind == "music" else (0.05, 10.0)
            if not (low <= dur <= high):
                raise BatchError(
                    "%s (%s): duration %s out of range for %s (%s..%s s)"
                    % (where, item_id, dur, kind, low, high)
                )
            it.duration = dur
        elif kind == "music":
            it.duration = MUSIC_DEFAULT_DURATION
        elif kind == "sfx":
            it.duration = SFX_DEFAULT_DURATION

        if row.get("seed") is not None:
            it.seed = _as_int(row.get("seed"), where, "seed")
        if row.get("lufs") is not None:
            it.lufs = _as_float(row.get("lufs"), where, "lufs")
        if row.get("out") is not None:
            it.out = str(row.get("out"))
        items.append(it)
    return items
