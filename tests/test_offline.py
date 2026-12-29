"""Proof that the pipeline needs no network: sockets are blocked during a run."""

from __future__ import annotations

import contextlib
import io
import socket
from pathlib import Path
from unittest import mock

from tests import TempDirCase, write_batch

from audiosuite.cli import main


def _blocked(*_a, **_k):
    raise OSError("network disabled in test")


class OfflineTests(TempDirCase):
    def test_pipeline_runs_with_network_blocked(self):
        batch = write_batch(self.tmp, [{"id": "o1", "kind": "tts", "text": "no network needed", "seed": 1}])
        out = Path(self.tmp) / "out"
        buf = io.StringIO()
        with mock.patch.object(socket, "socket", _blocked), mock.patch.object(socket, "create_connection", _blocked):
            with contextlib.redirect_stdout(buf):
                rc = main(["tts", "--batch", batch, "--out-dir", str(out)])
        self.assertEqual(rc, 0)
        self.assertTrue((out / "o1.wav").exists())
        self.assertTrue((out / "manifest.json").exists())


if __name__ == "__main__":
    import unittest

    unittest.main()
