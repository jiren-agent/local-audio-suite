"""End-to-end CLI tests (subprocess)."""

from __future__ import annotations

import hashlib
import json
import wave
from pathlib import Path

from tests import TempDirCase, run_cli, write_batch


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class CliTests(TempDirCase):
    def test_tts_pipeline_and_manifest(self):
        batch = write_batch(self.tmp, [{"id": "s1", "kind": "tts", "text": "hi there", "seed": 7}])
        out = Path(self.tmp) / "out"
        r = run_cli("tts", "--batch", batch, "--out-dir", str(out))
        self.assertEqual(r.returncode, 0, r.stderr)
        wav = out / "s1.wav"
        self.assertTrue(wav.exists())
        with wave.open(str(wav)) as w:
            self.assertEqual(w.getframerate(), 24000)
            self.assertEqual(w.getnchannels(), 1)
            self.assertEqual(w.getsampwidth(), 2)
        man = json.loads((out / "manifest.json").read_text())
        self.assertEqual(len(man["entries"]), 1)
        e = man["entries"][0]
        for key in ("input", "model", "seed", "duration_seconds", "license", "loudness_before_lufs", "loudness_after_lufs", "output_sha256"):
            self.assertIn(key, e)
        self.assertEqual(e["input"]["text"], "hi there")
        self.assertEqual(e["seed"], 7)
        self.assertEqual(e["model"], "audiosuite.synth.formant-tts.v1")
        self.assertAlmostEqual(e["loudness_after_lufs"], -14.0, delta=0.6)
        self.assertEqual(e["output_sha256"], sha256(wav))
        with wave.open(str(wav)) as w:
            self.assertAlmostEqual(e["duration_seconds"], w.getnframes() / 24000.0, places=2)

    def test_sfx_and_lufs_option(self):
        batch = write_batch(self.tmp, [{"id": "c1", "kind": "sfx", "prompt": "coin pickup", "duration": 0.4}])
        out = Path(self.tmp) / "out2"
        r = run_cli("sfx", "--batch", batch, "--out-dir", str(out), "--lufs", "-20", "--seed", "3")
        self.assertEqual(r.returncode, 0, r.stderr)
        man = json.loads((out / "manifest.json").read_text())
        e = man["entries"][0]
        self.assertEqual(e["target_lufs"], -20.0)
        self.assertAlmostEqual(e["loudness_after_lufs"], -20.0, delta=0.6)
        self.assertEqual(e["seed"], 3)

    def test_music_loopable_flag(self):
        batch = write_batch(self.tmp, [{"id": "m1", "kind": "music", "prompt": "calm loop", "duration": 2}])
        out = Path(self.tmp) / "out3"
        r = run_cli("music", "--batch", batch, "--out-dir", str(out))
        self.assertEqual(r.returncode, 0, r.stderr)
        man = json.loads((out / "manifest.json").read_text())
        e = man["entries"][0]
        self.assertTrue(e["loopable"])
        self.assertEqual(e["kind"], "music")

    def test_run_command_accepts_csv_and_appends_manifest(self):
        csv_text = (
            "id,kind,text,prompt,duration\n"
            "a1,tts,hello,,\n"
            "a2,sfx,,doorbell,0.4\n"
        )
        batch = write_batch(self.tmp, csv_text, name="mixed.csv")
        out = Path(self.tmp) / "out4"
        r = run_cli("run", "--batch", batch, "--out-dir", str(out))
        self.assertEqual(r.returncode, 0, r.stderr)
        man = json.loads((out / "manifest.json").read_text())
        self.assertEqual([x["kind"] for x in man["entries"]], ["tts", "sfx"])

        # a second run appends to the same manifest
        r2 = run_cli("run", "--batch", batch, "--out-dir", str(out))
        self.assertEqual(r2.returncode, 0, r2.stderr)
        man2 = json.loads((out / "manifest.json").read_text())
        self.assertEqual(len(man2["entries"]), 4)

    def test_measure_command(self):
        batch = write_batch(self.tmp, [{"id": "x", "kind": "sfx", "prompt": "click", "duration": 0.3}])
        out = Path(self.tmp) / "out5"
        r = run_cli("sfx", "--batch", batch, "--out-dir", str(out))
        self.assertEqual(r.returncode, 0, r.stderr)
        r2 = run_cli("measure", str(out / "x.wav"))
        self.assertEqual(r2.returncode, 0, r2.stderr)
        doc = json.loads(r2.stdout)
        self.assertAlmostEqual(doc["integrated_lufs"], -14.0, delta=0.6)

    def test_models_command(self):
        r = run_cli("models")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Kokoro-82M", r.stdout)
        self.assertIn("Apache-2.0", r.stdout)
