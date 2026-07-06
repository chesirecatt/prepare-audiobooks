from __future__ import annotations

import argparse
import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from unittest.mock import patch
import urllib.error
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "skills" / "prepare-audiobooks" / "scripts" / "research_metadata.py"
SPEC = importlib.util.spec_from_file_location("research_metadata", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MODULE)


class ResearchMetadataTests(unittest.TestCase):
    def test_valid_isbn_10_and_13(self) -> None:
        self.assertTrue(MODULE.valid_isbn("5-17-118366-X"))
        self.assertTrue(MODULE.valid_isbn("978-5-17-118366-0"))

    def test_invalid_isbn_checksum(self) -> None:
        self.assertFalse(MODULE.valid_isbn("978-5-17-118366-1"))

    def test_rsl_exact_isbn_search(self) -> None:
        lookup = MODULE.rsl_lookup("9785171183660", None, None)
        self.assertEqual(lookup["status"], "manual_verification_required")
        self.assertIn("isbn%3A9785171183660", lookup["search_url"])

    def test_candidate_does_not_claim_auto_selection(self) -> None:
        item = MODULE.candidate("test", "https://example.invalid", title="Book", match="title_author")
        self.assertLess(item["confidence"], 1)

    def test_transient_provider_error_is_retried(self) -> None:
        response = io.BytesIO(json.dumps({"ok": True}).encode())
        response.__enter__ = lambda value: value
        response.__exit__ = lambda *args: None
        with patch.object(MODULE.urllib.request, "urlopen", side_effect=[urllib.error.URLError("temporary"), response]) as call:
            with patch.object(MODULE.time, "sleep"):
                self.assertEqual(MODULE.get_json("https://example.invalid", 1), {"ok": True})
        self.assertEqual(call.call_count, 2)

    def test_rsl_html_parser_extracts_real_visible_fields(self) -> None:
        html = '''
        <div class="row search-container" data-id="01010100746">
          <div class="rsl-item-nocover-descr">Будущее : роман-утопия</div>
          <b class="js-item-authorinfo">Глуховский, Дмитрий Алексеевич</b>
          <span class="js-item-maininfo">Будущее / Дмитрий Глуховский. - Москва : АСТ, cop. 2019.; ISBN <b>978-5-17-118366-0</b></span>
          <a href="/ru/record/01010100746">Описание</a>
        </div>'''
        items = MODULE.parse_rsl_results(html, "9785171183660")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["title"], "Будущее : роман-утопия")
        self.assertEqual(items[0]["publisher"], "АСТ")
        self.assertEqual(items[0]["year"], 2019)
        self.assertEqual(items[0]["identifiers"]["rsl_record"], "01010100746")

    def test_provider_runtime_error_is_recorded_not_raised(self) -> None:
        # Regression: a RuntimeError from the experimental RSL adapter must be
        # recorded in errors[] and let other providers' results survive, instead
        # of crashing the whole research run.
        args = argparse.Namespace(isbn=None, doi=None, title="Book", author=None,
                                  language="ru", timeout=1, offline=False, rsl=True)
        surviving = [MODULE.candidate("open_library", "https://ol.invalid", title="Book")]
        with patch.object(MODULE, "openlibrary", return_value=surviving), \
             patch.object(MODULE, "google_books", return_value=[]), \
             patch.object(MODULE, "rsl_search",
                          side_effect=RuntimeError("RSL CSRF token not found; site layout changed")):
            result = MODULE.research(args)
        rsl_errors = [entry for entry in result["errors"] if entry["provider"] == "rsl_catalog"]
        self.assertEqual(len(rsl_errors), 1)
        self.assertIn("CSRF", rsl_errors[0]["error"])
        self.assertEqual([item["provider"] for item in result["candidates"]], ["open_library"])

    def test_openlibrary_isbn_response_maps_to_candidate(self) -> None:
        payload = {
            "ISBN:9785171183660": {
                "url": "https://openlibrary.org/books/OL1M",
                "title": "Будущее",
                "authors": [{"name": "Дмитрий Глуховский"}],
                "publishers": [{"name": "АСТ"}],
                "publish_date": "2019",
                "subjects": [{"name": "Fiction"}],
                "cover": {"large": "https://covers.openlibrary.org/b/id/1-L.jpg"},
                "identifiers": {"isbn_13": ["9785171183660"]},
            }
        }
        with patch.object(MODULE, "get_json", return_value=payload) as call:
            candidates = MODULE.openlibrary("9785171183660", None, None, 1)
        self.assertEqual(call.call_count, 1)
        self.assertEqual(len(candidates), 1)
        item = candidates[0]
        self.assertEqual(item["provider"], "open_library")
        self.assertEqual(item["match"], "isbn")
        self.assertEqual(item["confidence"], 1.0)
        self.assertEqual(item["source_url"], "https://openlibrary.org/books/OL1M")
        self.assertEqual(item["title"], "Будущее")
        self.assertEqual(item["authors"], ["Дмитрий Глуховский"])
        self.assertEqual(item["publisher"], "АСТ")
        self.assertEqual(item["year"], 2019)
        self.assertEqual(item["cover_url"], "https://covers.openlibrary.org/b/id/1-L.jpg")
        self.assertEqual(item["identifiers"], {"isbn_13": ["9785171183660"]})

    def test_google_books_isbn_response_maps_to_candidate(self) -> None:
        payload = {
            "items": [
                {
                    "volumeInfo": {
                        "title": "Future",
                        "authors": ["Dmitry Glukhovsky"],
                        "publisher": "AST",
                        "publishedDate": "2019-05-01",
                        "description": "A novel.",
                        "categories": ["Fiction"],
                        "infoLink": "https://books.google/info",
                        "imageLinks": {"thumbnail": "https://books.google/thumb.jpg"},
                        "industryIdentifiers": [{"type": "ISBN_13", "identifier": "9785171183660"}],
                    }
                }
            ]
        }
        with patch.object(MODULE, "get_json", return_value=payload):
            candidates = MODULE.google_books("9785171183660", None, None, 1)
        self.assertEqual(len(candidates), 1)
        item = candidates[0]
        self.assertEqual(item["provider"], "google_books")
        self.assertEqual(item["match"], "isbn")
        self.assertEqual(item["source_url"], "https://books.google/info")
        self.assertEqual(item["title"], "Future")
        self.assertEqual(item["authors"], ["Dmitry Glukhovsky"])
        self.assertEqual(item["publisher"], "AST")
        self.assertEqual(item["year"], 2019)
        self.assertEqual(item["description"], "A novel.")
        self.assertEqual(item["cover_url"], "https://books.google/thumb.jpg")
        self.assertEqual(item["identifiers"], {"isbn_13": "9785171183660"})

    def test_crossref_doi_response_maps_to_candidate(self) -> None:
        payload = {
            "message": {
                "title": ["A Crossref Work"],
                "author": [{"given": "Jane", "family": "Doe"}],
                "publisher": "Elsevier",
                "published-print": {"date-parts": [[2019, 5, 1]]},
                "abstract": "Abstract text.",
                "subject": ["Computer Science"],
                "URL": "https://doi.org/10.1000/xyz",
            }
        }
        with patch.object(MODULE, "get_json", return_value=payload):
            candidates = MODULE.crossref("10.1000/xyz", 1)
        self.assertEqual(len(candidates), 1)
        item = candidates[0]
        self.assertEqual(item["provider"], "crossref")
        self.assertEqual(item["match"], "doi")
        self.assertEqual(item["confidence"], 1.0)
        self.assertEqual(item["title"], "A Crossref Work")
        self.assertEqual(item["authors"], ["Jane Doe"])
        self.assertEqual(item["publisher"], "Elsevier")
        self.assertEqual(item["year"], 2019)
        self.assertEqual(item["description"], "Abstract text.")
        self.assertEqual(item["identifiers"], {"doi": "10.1000/xyz"})

    def test_non_retryable_http_error_is_not_retried(self) -> None:
        error = urllib.error.HTTPError("https://x.invalid", 404, "Not Found", None, None)
        with patch.object(MODULE.urllib.request, "urlopen", side_effect=error) as call:
            with patch.object(MODULE.time, "sleep") as sleep:
                with self.assertRaises(urllib.error.HTTPError):
                    MODULE.get_json("https://x.invalid", 1)
        self.assertEqual(call.call_count, 1)
        sleep.assert_not_called()

    def test_retryable_http_error_gives_up_after_three_attempts(self) -> None:
        error = urllib.error.HTTPError("https://x.invalid", 503, "Busy", None, None)
        with patch.object(MODULE.urllib.request, "urlopen", side_effect=[error, error, error]) as call:
            with patch.object(MODULE.time, "sleep"):
                with self.assertRaises(urllib.error.HTTPError):
                    MODULE.get_json("https://x.invalid", 1)
        self.assertEqual(call.call_count, 3)

    def _run_main(self, *argv: str) -> int:
        with patch.object(sys, "argv", ["research_metadata.py", *argv]):
            with contextlib.redirect_stdout(io.StringIO()):
                return MODULE.main()

    def test_cli_offline_writes_report_and_exits_zero(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "meta.json"
            code = self._run_main("--title", "Book", "--offline", "--output", str(output))
            self.assertEqual(code, 0)
            data = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(data["decision"], "manual_confirmation_required")
            self.assertEqual(data["query"]["title"], "Book")
            self.assertEqual(data["candidates"], [])

    def test_cli_rejects_invalid_isbn(self) -> None:
        with self.assertRaises(ValueError):
            self._run_main("--isbn", "978-5-17-118366-1", "--offline")


if __name__ == "__main__":
    unittest.main()
