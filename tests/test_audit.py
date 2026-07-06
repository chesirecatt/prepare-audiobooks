from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "skills" / "prepare-audiobooks" / "scripts" / "audit_library.py"
SPEC = importlib.util.spec_from_file_location("audit_library", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MODULE)


class AuditHelperTests(unittest.TestCase):
    def test_natural_key_orders_numbers_numerically(self) -> None:
        names = ["10.mp3", "2.mp3", "1.mp3"]
        ordered = sorted(names, key=lambda value: MODULE.natural_key(Path(value)))
        self.assertEqual(ordered, ["1.mp3", "2.mp3", "10.mp3"])

    def test_natural_key_is_case_insensitive(self) -> None:
        self.assertEqual(MODULE.natural_key(Path("Part 2")), MODULE.natural_key(Path("part 2")))

    def test_valid_image_accepts_known_formats(self) -> None:
        self.assertTrue(MODULE.valid_image(b"\xff\xd8\xff\xe0 jpeg body"))
        self.assertTrue(MODULE.valid_image(b"\x89PNG\r\n\x1a\n png body"))
        self.assertTrue(MODULE.valid_image(b"GIF89a gif body"))
        self.assertTrue(MODULE.valid_image(b"RIFF\x00\x00\x00\x00WEBPvp8 body"))

    def test_valid_image_rejects_non_images(self) -> None:
        self.assertFalse(MODULE.valid_image(b"not an image at all"))
        self.assertFalse(MODULE.valid_image(b"RIFF\x00\x00\x00\x00AVI  not webp"))
        self.assertFalse(MODULE.valid_image(b""))

    def test_sha256_matches_hashlib(self) -> None:
        payload = b"prepare-audiobooks audit fixture" * 8
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample.bin"
            path.write_bytes(payload)
            self.assertEqual(MODULE.sha256(path), hashlib.sha256(payload).hexdigest())

    def _run_main(self, *argv: str) -> tuple[int, str]:
        buffer = io.StringIO()
        with patch.object(sys, "argv", ["audit_library.py", *argv]):
            with contextlib.redirect_stdout(buffer):
                code = MODULE.main()
        return code, buffer.getvalue()

    def test_cli_exit_zero_on_empty_library(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            code, output = self._run_main(directory)
        self.assertEqual(code, 0)
        self.assertIn("SUMMARY files=0", output)

    def test_cli_exit_one_on_unreadable_mp3(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            book = Path(directory) / "book"
            book.mkdir()
            (book / "01.mp3").write_bytes(b"not a real mpeg stream")
            code, output = self._run_main(directory)
        self.assertEqual(code, 1)
        self.assertIn("ERROR", output)


if __name__ == "__main__":
    unittest.main()
