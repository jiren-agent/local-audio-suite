"""Unit tests for local-audio-suite (stdlib unittest only).

Run:  python -m unittest discover -s tests -v
"""

from __future__ import annotations

import json
import math
import os
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def write_batch(tmpdir, items, name="batch.json"):
    p = Path(tmpdir) / name
    p.write_text(json.dumps(items) if isinstance(items, (list, dict)) else items, encoding="utf-8")
    return str(p)


def run_cli(*args):
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT) + os.pathsep + env.get("PYTHONPATH", "")
    return subprocess.run(
        [sys.executable, "-m", "audiosuite", *args],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=600,
        env=env,
    )


class TempDirCase(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory(prefix="audiosuite-test-")
        self.tmp = self._td.name

    def tearDown(self):
        self._td.cleanup()
