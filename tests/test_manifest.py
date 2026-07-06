from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "skills" / "prepare-audiobooks" / "scripts" / "normalize_from_manifest.py"
SPEC = importlib.util.spec_from_file_location("normalize_from_manifest", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MODULE)


class ManifestTests(unittest.TestCase):
    def test_supported_steam_languages(self) -> None:
        self.assertEqual(
            set(MODULE.LOCALES),
            {"en", "zh-CN", "ru", "es-ES", "pt-BR", "de", "ja", "fr", "pl", "ko"},
        )

    def test_generated_titles_are_localized(self) -> None:
        expected = {
            "en": "Part 007",
            "zh-CN": "第007部分",
            "ru": "Часть 007",
            "es-ES": "Parte 007",
            "pt-BR": "Parte 007",
            "de": "Teil 007",
            "ja": "パート 007",
            "fr": "Partie 007",
            "pl": "Część 007",
            "ko": "파트 007",
        }
        for language, title in expected.items():
            with self.subTest(language=language):
                self.assertEqual(MODULE.generated_track_title(language, 7), title)

    def test_folder_with_series_number(self) -> None:
        book = {
            "author": "Имя Автора",
            "title": "Название",
            "series": "Цикл",
            "series_part": 3,
        }
        self.assertEqual(MODULE.folder_name(book), "Имя Автора - Цикл - 03 - Название")

    def test_folder_without_series(self) -> None:
        book = {"author": "Автор", "title": "Название"}
        self.assertEqual(MODULE.folder_name(book), "Автор - Название")

    def test_folder_with_series_without_part(self) -> None:
        book = {"author": "Автор", "title": "Название", "series": "Цикл"}
        self.assertEqual(MODULE.folder_name(book), "Автор - Цикл - Название")

    def test_invalid_metadata_sources_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            manifest = {
                "source_root": directory,
                "output": str(Path(directory) / "out"),
                "books": [
                    {"sources": ["book"], "author": "A", "title": "T",
                     "metadata_sources": ["not-a-url"]}
                ],
            }
            with self.assertRaisesRegex(RuntimeError, "metadata_sources"):
                MODULE.validate_manifest(manifest)

    def test_non_positive_series_part_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            manifest = {
                "source_root": directory,
                "output": str(Path(directory) / "out"),
                "books": [
                    {"sources": ["book"], "author": "A", "title": "T",
                     "series": "S", "series_part": 0}
                ],
            }
            with self.assertRaisesRegex(RuntimeError, "series_part"):
                MODULE.validate_manifest(manifest)

    def test_duplicate_folder_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            manifest = {
                "source_root": directory,
                "output": str(Path(directory) / "out"),
                "books": [
                    {"sources": ["a"], "author": "Автор", "title": "Книга"},
                    {"sources": ["b"], "author": "Автор", "title": "Книга"},
                ],
            }
            with self.assertRaisesRegex(RuntimeError, "duplicate output folder"):
                MODULE.validate_manifest(manifest)

    def test_unsupported_language_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            manifest = {
                "source_root": directory,
                "output": str(Path(directory) / "out"),
                "books": [
                    {"sources": ["book"], "author": "Author", "title": "Book", "language": "xx"}
                ],
            }
            with self.assertRaisesRegex(RuntimeError, "unsupported language"):
                MODULE.validate_manifest(manifest)

    def test_isbn_checksum_is_validated(self) -> None:
        self.assertTrue(MODULE.valid_isbn("978-5-17-118366-0"))
        self.assertFalse(MODULE.valid_isbn("978-5-17-118366-1"))

    def test_missing_cover_is_rejected_before_copying(self) -> None:
        # Regression: --check must fail up front (not after copying every file at
        # the post-tag step) when no book-level cover is set and a source file has
        # no embedded APIC.
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            track = root / "01.mp3"
            track.write_bytes(b"placeholder without an id3 header")
            book = {"sources": ["01.mp3"], "author": "A", "title": "T"}
            with self.assertRaisesRegex(RuntimeError, "no embedded cover"):
                MODULE.check_cover_coverage(root, book, [track])

    def test_book_level_cover_satisfies_coverage(self) -> None:
        # Regression: a valid book-level cover clears the coverage check without
        # inspecting source files.
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "cover.jpg").write_bytes(b"\xff\xd8\xff\xe0 jpeg body")
            book = {"sources": ["01.mp3"], "author": "A", "title": "T", "cover": "cover.jpg"}
            self.assertIsNone(MODULE.check_cover_coverage(root, book, []))

    def _run_main(self, *argv: str) -> int:
        with patch.object(sys, "argv", ["normalize_from_manifest.py", *argv]):
            with contextlib.redirect_stdout(io.StringIO()):
                return MODULE.main()

    def test_cli_refuses_existing_output(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / "out"
            output.mkdir()
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps({
                "source_root": str(root),
                "output": str(output),
                "books": [{"sources": ["x"], "author": "A", "title": "T"}],
            }), encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "refusing to overwrite"):
                self._run_main(str(manifest), "--check")


if __name__ == "__main__":
    unittest.main()
