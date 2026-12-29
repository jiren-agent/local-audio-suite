"""Error-path tests: bad input and missing model -> clear message, exit code 2."""

from __future__ import annotations

import unittest
from pathlib import Path

from tests import TempDirCase, run_cli, write_batch


class ErrorTests(TempDirCase):
    def test_missing_backend_model_is_clear(self):
        batch = write_batch(self.tmp, [{"id": "t", "kind": "tts", "text": "hello"}])
        out = Path(self.tmp) / "o1"
        r = run_cli("tts", "--batch", batch, "--out-dir", str(out), "--backend", "kokoro")
        self.assertEqual(r.returncode, 2)
        self.assertIn("not installed", r.stderr)
        self.assertIn("synth", r.stderr)

    def test_unknown_backend_is_clear(self):
        batch = write_batch(self.tmp, [{"id": "t", "kind": "tts", "text": "hello"}])
        r = run_cli("tts", "--batch", batch, "--out-dir", str(Path(self.tmp) / "o2"), "--backend", "nope")
        self.assertEqual(r.returncode, 2)
        self.assertIn("unknown tts backend", r.stderr)

    def test_missing_batch_file(self):
        r = run_cli("tts", "--batch", self.tmp + "/missing.json")
        self.assertEqual(r.returncode, 2)
        self.assertIn("not found", r.stderr)

    def test_missing_text_field(self):
        batch = write_batch(self.tmp, [{"id": "t", "kind": "tts"}])
        r = run_cli("tts", "--batch", batch, "--out-dir", str(Path(self.tmp) / "o3"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("text", r.stderr)

    def test_bad_kind(self):
        batch = write_batch(self.tmp, [{"id": "t", "kind": "podcast", "prompt": "x"}])
        r = run_cli("run", "--batch", batch, "--out-dir", str(Path(self.tmp) / "o4"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("kind", r.stderr)

    def test_duration_out_of_range(self):
        batch = write_batch(self.tmp, [{"id": "m", "kind": "music", "prompt": "x", "duration": 9999}])
        r = run_cli("music", "--batch", batch, "--out-dir", str(Path(self.tmp) / "o5"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("duration", r.stderr)

    def test_broken_json(self):
        p = Path(self.tmp) / "broken.json"
        p.write_text("[{\"id\": ")
        r = run_cli("sfx", "--batch", str(p), "--out-dir", str(Path(self.tmp) / "o6"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("cannot parse JSON", r.stderr)


if __name__ == "__main__":
    unittest.main()
