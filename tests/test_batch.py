"""Batch parsing / validation tests."""

from __future__ import annotations

import unittest

from tests import TempDirCase, write_batch

from audiosuite.batch import BatchError, load_batch, validate_items


class BatchTests(TempDirCase):
    def test_json_list(self):
        p = write_batch(self.tmp, [{"id": "a", "kind": "sfx", "prompt": "coin"}])
        rows = load_batch(p)
        items = validate_items(rows)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].id, "a")
        self.assertEqual(items[0].kind, "sfx")
        self.assertEqual(items[0].duration, 1.2)  # default

    def test_json_wrapped_dict(self):
        p = write_batch(self.tmp, {"items": [{"id": "b", "kind": "music", "prompt": "calm loop", "duration": 8}]})
        items = validate_items(load_batch(p))
        self.assertEqual(items[0].duration, 8.0)

    def test_csv(self):
        p = write_batch(
            self.tmp,
            "id,kind,text,prompt,duration,seed\n"
            "c1,tts,hello world,,,5\n"
            "c2,music,,upbeat synth,10,\n",
            name="batch.csv",
        )
        items = validate_items(load_batch(p))
        self.assertEqual([i.kind for i in items], ["tts", "music"])
        self.assertEqual(items[0].seed, 5)
        self.assertIsNone(items[1].seed)

    def test_default_kind_applies_when_missing(self):
        p = write_batch(self.tmp, [{"id": "x", "text": "hi there"}, {"id": "y", "text": "again"}])
        items = validate_items(load_batch(p), default_kind="tts")
        self.assertEqual({i.kind for i in items}, {"tts"})

    def test_missing_text_is_a_clear_error(self):
        p = write_batch(self.tmp, [{"id": "x", "kind": "tts"}])
        with self.assertRaises(BatchError) as ctx:
            validate_items(load_batch(p))
        self.assertIn("text", str(ctx.exception))

    def test_unknown_kind(self):
        p = write_batch(self.tmp, [{"id": "x", "kind": "video", "prompt": "x"}])
        with self.assertRaises(BatchError) as ctx:
            validate_items(load_batch(p))
        self.assertIn("kind", str(ctx.exception))

    def test_duration_out_of_range(self):
        p = write_batch(self.tmp, [{"id": "x", "kind": "music", "prompt": "x", "duration": 0.5}])
        with self.assertRaises(BatchError) as ctx:
            validate_items(load_batch(p))
        self.assertIn("duration", str(ctx.exception))

    def test_bad_duration_type(self):
        p = write_batch(self.tmp, [{"id": "x", "kind": "sfx", "prompt": "x", "duration": "abc"}])
        with self.assertRaises(BatchError):
            validate_items(load_batch(p))

    def test_bad_json(self):
        p = write_batch(self.tmp, "{not json", name="bad.json")
        with self.assertRaises(BatchError):
            load_batch(p)

    def test_missing_file(self):
        with self.assertRaises(BatchError):
            load_batch(self.tmp + "/nope.json")


if __name__ == "__main__":
    unittest.main()
