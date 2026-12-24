"""Offline tests for the pinned research dataset and its loader."""

import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from data import download


class DownloadTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.dest = Path(work.name)
        buf = io.BytesIO()
        with ZipFile(buf, "w") as z:
            z.writestr("runs/row.jsonl", b"{}\n")
        self.blob = buf.getvalue()
        self.name = "test.zip"
        expected = {
            "bytes": len(self.blob),
            "sha256": hashlib.sha256(self.blob).hexdigest(),
        }
        self.enterContext(patch.dict(download.FILES, {self.name: expected}))

    def test_reuses_verified_zip_and_preserves_user_files(self):
        with patch.object(
            download, "urlopen", return_value=io.BytesIO(self.blob)
        ) as get:
            for _ in range(2):
                path = download.fetch(self.name, "https://example.org", self.dest)
                download.unpack(path, self.dest)
            get.assert_called_once()
        row = self.dest / "runs/row.jsonl"
        row.write_bytes(b"custom")
        with self.assertRaises(FileExistsError):
            download.unpack(path, self.dest)
        self.assertEqual(row.read_bytes(), b"custom")

    def test_rejects_corruption_before_unpacking(self):
        damaged = b"X" + self.blob[1:]
        with (
            patch.object(download, "urlopen", return_value=io.BytesIO(damaged)),
            self.assertRaises(ValueError),
        ):
            download.fetch(self.name, "https://example.org", self.dest)
        self.assertEqual(list(self.dest.iterdir()), [])

    def test_interrupted_extraction_is_retryable(self):
        path = self.dest / self.name
        path.write_bytes(self.blob)
        with (
            patch.object(download, "copyfileobj", side_effect=OSError),
            self.assertRaises(OSError),
        ):
            download.unpack(path, self.dest)
        self.assertEqual(list((self.dest / "runs").iterdir()), [])
        download.unpack(path, self.dest)
        self.assertEqual((self.dest / "runs/row.jsonl").read_bytes(), b"{}\n")

    def test_documented_example(self):
        sample = json.loads((download.HERE / "sample/history.json").read_text())
        self.assertEqual(sample["id"], "r1-main-00018")
        self.assertEqual(
            [
                sample["expected"][key]["metrics"]["R"]
                for key in ("Z_rand75", "Z_struct75", "M_rand75", "M_struct75")
            ],
            [0, 1, 0, 0],
        )
