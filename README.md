# Local Audio Suite

An offline-first audio pipeline for small video production: **text-to-speech voiceover**, **loopable background music from a text prompt**, and **short sound effects**, all running locally on modest hardware under clean, commercial-safe licences.

One CLI (`python -m audiosuite`), JSON **or** CSV batch files, 24 kHz / 16-bit / mono WAV output, and a JSON manifest that records for every render: **input, model, seed, duration, licence**, loudness before/after, peak level and the output SHA-256.

**Core has zero third-party dependencies** (Python standard library only).

> Python ≥ 3.11 is declared in `pyproject.toml` (the bounty requirement). The suite was verified on **Python 3.11.18** (41/41 tests pass; all five sample WAVs byte-identical to the ones shipped) and on Python 3.10.12, the only interpreter preinstalled on the build phone. No third-party packages are needed for any test or sample in this repository.

---

## Bounty checklist (where each required feature lives)

| # | requirement | where |
|---|---|---|
| 1 | Three pipelines, **one CLI**; JSON/CSV batch; manifest with input, model, seed, duration, licence | `audiosuite/cli.py` · `audiosuite/batch.py` · manifest example below |
| 2 | Only commercial-use model weights; every model named with source + licence | [Models and licences](#models-and-licences-the-core-of-this-bounty) · `python -m audiosuite models` · `audiosuite/backends.py` |
| 3 | Voice cloning only with consent (we simply **do not offer cloning**) | see [Voice cloning](#voice-cloning) — no cloning code exists in the repo |
| 4 | Runs on an ordinary CPU; measured runtime per audio minute; small/mock path for offline CI | [Measured performance](#measured-performance-test-machine) · `--backend synth` (built in, no weights) |
| 5 | Loudness to −14 LUFS (configurable), before/after in manifest | `audiosuite/loudness.py` (ITU-R BS.1770-4) · manifest fields `loudness_before_lufs` / `loudness_after_lufs` |
| 6 | Sample outputs + exact commands | `samples/out/*.wav` · `samples/commands.txt` · `samples/out/manifest.json` |
| 7 | Tests: batch parsing, manifest fields, loudness tolerance, missing-model & bad-input errors, offline mock path | `tests/` — 41 tests, `python -m unittest discover -s tests` |

---

## Quick start

```bash
# 1) the three pipelines (writes samples/out/*.wav + samples/out/manifest.json)
python -m audiosuite tts   --batch samples/batch_tts.json   --out-dir samples/out
python -m audiosuite music --batch samples/batch_music.json --out-dir samples/out
python -m audiosuite sfx   --batch samples/batch_sfx.json   --out-dir samples/out

# 2) a mixed batch from CSV (kind column), one command for all pipelines
python -m audiosuite run --batch samples/batch_mixed.csv --out-dir samples/out

# 3) helpers
python -m audiosuite measure samples/out/tts_welcome.wav    # prints integrated LUFS + peak
python -m audiosuite models                                 # model / source / licence table

# 4) tests (41 tests; ~1 min on the build phone, a few seconds on a laptop)
python -m unittest discover -s tests -v
```

Common options: `--lufs -14` (target loudness) · `--seed 0` (default seed) · `--backend synth` · `--out-dir out` · `--manifest path` · `--quiet`.

Exit codes: `0` ok · `1` unexpected error · `2` input error (bad batch, missing model/backend) with a clear one-line message on stderr.

### Batch files

JSON — a list, or `{"items": [...]}`:

```json
{"items": [
  {"id": "tts_welcome", "kind": "tts", "text": "Every sound here was made offline.", "voice": "neutral", "seed": 101},
  {"id": "music_demo_loop", "kind": "music", "prompt": "calm 90 bpm warm synth loop", "duration": 20, "seed": 7},
  {"id": "sfx_coin", "kind": "sfx", "prompt": "coin pickup reward", "duration": 0.6, "seed": 13}
]}
```

CSV — same fields as columns (`id,kind,text,prompt,duration,seed,voice,lufs,out`; empty cells are ignored):

```csv
id,kind,text,prompt,duration,seed,voice,out
csv_tts_1,tts,The batch CSV format works the same as JSON,,,1,low,csv_tts_1.wav
csv_sfx_1,sfx,,coin pickup,0.5,2,,csv_sfx_1.wav
```

Validation is strict and the errors are actionable: missing `text` / `prompt`, unknown `kind`, non-numeric or out-of-range `duration` (music 2–300 s, sfx 0.05–10 s), unreadable JSON/CSV, unknown or uninstalled backend — all exit with code 2 and a message that names the item and field.

### Manifest (one entry per render, appended across runs)

```json
{
  "id": "tts_welcome",
  "kind": "tts",
  "input": {"text": "Local Audio Suite. Every sound here was made offline, ..."},
  "backend": "synth",
  "model": "audiosuite.synth.formant-tts.v1",
  "model_source": "built-in (no weights)",
  "model_license": "MIT",
  "seed": 101,
  "duration_seconds": 9.305,
  "sample_rate": 24000,
  "channels": 1,
  "target_lufs": -14.0,
  "loudness_before_lufs": -18.74,
  "loudness_after_lufs": -14.04,
  "peak_dbfs_after": -1.99,
  "gain_db": 5.86,
  "loopable": false,
  "output_file": "samples/out/tts_welcome.wav",
  "output_sha256": "2721395c65a54293c158af652642da7d2d0b2e153a3a59f774c69e5a4f4e3e52",
  "license": "CC0-1.0 (generated audio) / MIT (pipeline code)",
  "elapsed_seconds": 6.39
}
```

(The complete manifest for the shipped samples is `samples/out/manifest.json`, 5 entries.)

---

## How it works

```
audiosuite/
  cli.py        argparse CLI: tts | music | sfx | run | measure | models
  batch.py      JSON/CSV batch loading + validation (BatchError / BackendUnavailable)
  backends.py   backend registry, model + licence metadata, optional Kokoro adapter
  tts.py        synth backend: formant speech synthesizer (no weights)
  music.py      synth backend: procedural loop synthesizer (cyclic buffer → seamless loop)
  sfx.py        synth backend: keyword recipes + deterministic fallback
  loudness.py   ITU-R BS.1770-4 integrated loudness + gain normalizer (peak ceiling)
  wavio.py      16-bit PCM WAV read/write, sha256
```

* **tts** — deterministic formant synthesizer: a glottal pulse train (declining pitch contour) drives two resonators per vowel; consonants are noise bursts (plosives), high-passed noise (fricatives) or short voiced murmurs (sonorants). Text is tokenised into vowel/consonant/gap segments; voice presets set the base pitch (`neutral` 165 Hz, `low` 110 Hz, `high` 215 Hz).
* **music** — the prompt picks tempo/mode/arrangement keywords (`fast`, `slow`, `calm`, `dark`, …); the seed picks key, chord progression and small variations. Bass, pad, arpeggio and drums are written into a **cyclic buffer** (indices wrap around the buffer end), so the result is exactly periodic: the last sample continues into the first with no seam (measured seam step on the shipped loop: 0.00000 vs median adjacent step 0.0135). Duration is quantised to whole bars.
* **sfx** — small named recipes triggered by keywords (`doorbell`, `whoosh`, `coin`/`pickup`, `laser`, `explosion`, `click`, `jump`, `power up`/`win`, `alarm`) plus a deterministic hash-based fallback so any prompt renders.
* **loudness** — K-weighting = the BS.1770 two-stage filter (a +4 dB high shelf at 1.68 kHz, then a 38 Hz high-pass), re-derived for any sample rate from the same analogue prototypes the reference implementations use; 400 ms blocks with 75 % overlap; absolute gate −70 LUFS and relative gate −10 LU. `normalize()` applies a gain toward the target, soft-limits at a −1 dBFS ceiling with a tanh knee, and iterates (stops if the limiter saturates). Before/after values go into the manifest.
* **determinism** — same input + same seed ⇒ byte-identical WAV (tested).

---

## Models and licences (the core of this bounty)

**Rule applied: the licence of the weights decides**, not the licence of the code. A permissive code repo with non-commercial weights is an automatic no.

### Shipped here — default, no weights

| pipeline | model id | source | licence |
|---|---|---|---|
| tts | `audiosuite.synth.formant-tts.v1` | this repository (`audiosuite/tts.py`) | MIT (code); **no weights** |
| music | `audiosuite.synth.procedural-loop.v1` | this repository (`audiosuite/music.py`) | MIT (code); **no weights** |
| sfx | `audiosuite.synth.procedural-sfx.v1` | this repository (`audiosuite/sfx.py`) | MIT (code); **no weights** |

These are algorithmic synthesizers: nothing is downloaded, nothing is shipped except code. That is also the small/mock path required for offline CI (item 4).

### Neural models with commercial-use weights (optional / documented)

| pipeline | model | official source | code licence | **weights licence** | state in this build |
|---|---|---|---|---|---|
| tts | **Kokoro-82M** (82 M params) | https://huggingface.co/hexgrad/Kokoro-82M · code: https://github.com/hexgrad/kokoro | Apache-2.0 | **Apache-2.0** | adapter implemented (`--backend kokoro`), written from the official quick start; **not executed on the build phone** (no torch there) — missing package → clear error |
| music | **ACE-Step v1 3.5B** | https://huggingface.co/ACE-Step/ACE-Step-v1-3.5B | Apache-2.0 | **Apache-2.0** | documented only (not wired) |
| music | **ACE-Step 1.5** | https://github.com/ace-step/ACE-Step-1.5 | MIT | **MIT** | documented only |
| sfx | **MOSS-SoundEffect-v2.0** (1.3 B DiT, ≤30 s, 48 kHz) | https://huggingface.co/OpenMOSS-Team/MOSS-SoundEffect-v2.0 | Apache-2.0 | **Apache-2.0** | documented only |
| sfx | **SFX-Forge-78M-DiT** (78 M, 24 kHz, 0.05–4 s) | https://huggingface.co/aretaic/SFX-Forge-78M-DiT | MIT | **MIT** | documented only; small enough for a laptop |

### Deliberately excluded — weights are not licensed for unrestricted commercial use

| model | weights licence | why excluded |
|---|---|---|
| MusicGen / AudioGen (Meta AudioCraft) | CC-BY-NC 4.0 | non-commercial weights |
| AudioLDM 2 | CC-BY-NC-SA | non-commercial |
| MMAudio | CC-BY-NC 4.0 (code is MIT) | non-commercial checkpoints |
| ThinkSound | research / education only | not commercial |
| Stable Audio Open / Stable Audio 3 | Stability AI Community Licence (not OSI; revenue-capped, registration required) | not a permissive licence → excluded under rule 2 |
| HunyuanVideo-Foley | Tencent Hunyuan Community Licence (territory limits) | not permissive |

All licence facts above were checked against the official model cards / repositories (December 2026). `python -m audiosuite models` prints the same table for the models wired in this build.

### Voice cloning

**Not offered.** There is no cloning code anywhere in this repository, no "clone this voice" option, and the optional Kokoro-82M path only uses its fixed official voice packs. If a future maintainer adds cloning, the README must restrict it to the user's own voice or voices with documented consent, with a warning — as the bounty requires.

### Generated audio licence

Outputs produced by the shipped backends are released **CC0-1.0** (no attribution needed). The pipeline code is MIT (see `LICENSE`). The neural models above keep their own licences (attribution notices preserved).

---

## Measured performance (test machine)

Test machine: **vivo Y83 phone** — Android 8.1, 8 cores, 3.8 GB RAM, no GPU, **Python 3.10.12**, pure-Python core (numpy not used).

| pipeline | sample | audio length | wall time (incl. loudness normalise + WAV write) | per audio minute |
|---|---|---|---|---|
| tts | `tts_welcome` | 9.31 s | 6.39 s | ≈ 41 s |
| music | `music_demo_loop` | 20.00 s | 24.59 s | ≈ 74 s |
| sfx | 3 items (`doorbell`, `whoosh`, `coin`) | 2.90 s total | 2.04 s total | ≈ 42 s |

(Times are the `elapsed_seconds` recorded in `samples/out/manifest.json`; whole-command wall times above match: 7.1 s / 25.3 s / 3.1 s including interpreter start. On Python 3.11.18 the 20 s music loop rendered in 18.9 s wall.)

So a 1-minute voiceover renders in about 40 s on this phone's CPU; a desktop CPU is typically an order of magnitude faster for this pure-Python code (not measured here). No GPU is required anywhere. The optional Kokoro-82M path is CPU-friendly per its model card; ACE-Step 1.5 is documented for GPUs with ≤ 4 GB VRAM.

## Tests

`python -m unittest discover -s tests -v` — **41 tests**, all passing: 54.7 s on Python 3.10.12 and 42.2 s on Python 3.11.18 (build phone). Re-running the three sample commands under 3.11.18 reproduces the shipped WAVs **byte-for-byte** (same SHA-256: `tts_welcome.wav` 2721395c…, `music_demo_loop.wav` 6d638275…, all three SFX).

| file | covers |
|---|---|
| `tests/test_batch.py` | JSON list / wrapped dict / CSV parsing, default kind, missing `text`, unknown `kind`, bad/out-of-range `duration`, broken JSON, missing file |
| `tests/test_loudness.py` | sine baseline (−3.07 LUFS for a 0 dBFS 997 Hz mono sine), normalise to −14 ±0.15 (sine & noise), custom target −20, silence → `None`, absolute gate drops a quiet tail, peak ceiling + limiter re-gain |
| `tests/test_synth.py` | determinism (same seed = identical), text-length scaling, music loop length = whole bars, loop seam continuity, prompt changes render, SFX recipes + fallback, duration clamp |
| `tests/test_cli.py` | end-to-end subprocess runs for tts / sfx / music / `run` with CSV, manifest fields (input, model, seed, duration, licence, loudness before/after, sha256), `--lufs` and `--seed` options, manifest append, `measure`, `models` |
| `tests/test_errors.py` | missing model/backend → exit 2 + "not installed" message; unknown backend; missing batch file; missing text; bad kind; duration out of range; broken JSON |
| `tests/test_offline.py` | the whole pipeline runs with `socket.socket` / `socket.create_connection` patched to raise → proves the offline path uses no network |

Independent loudness cross-check (not part of the test suite): the shipped samples measured with ffmpeg's `ebur128` filter give **−14.0 / −13.9 / −13.9 LUFS** vs our own **−14.04 / −14.01 / −14.00**.

## Known limitations (honest notes)

* The shipped synth backend's speech is a **robotic formant voice**, not neural-TTS quality — it exists so the whole thing runs offline with zero downloads; the same CLI switches to Kokoro-82M with `--backend kokoro` once the optional packages are installed.
* Only the Kokoro adapter is implemented; it was written from the official quick start but not executed on the build phone (no torch). ACE-Step / MOSS-SoundEffect / SFX-Forge are documented, not wired.
* Loudness is validated against analytic expectations and ffmpeg's ebur128 on the samples, but the BS.1770 implementation is a from-scratch pure-Python port (mono only, 24 kHz).
* Output is 24 kHz / 16-bit / mono WAV only.
* Music loop length is quantised to whole bars (round to nearest bar, minimum 2 bars), so `duration` is approximate.
* The build phone's system interpreter is 3.10.12; Python 3.11.18 verification used a uv-managed CPython on the same phone (41/41 tests, byte-identical samples).

## Repository layout

```
README.md              this file
LICENSE                MIT
pyproject.toml         packaging (requires-python >= 3.11, zero dependencies)
audiosuite/            the package (see "How it works")
tests/                 41 stdlib unittest tests
samples/               batch files, out/*.wav, out/manifest.json, commands.txt
```

## Licence

MIT — see `LICENSE`. Generated audio samples: CC0-1.0.
