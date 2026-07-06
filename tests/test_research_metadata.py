from __future__ import annotations

import argparse
import importlib.util
import io
import json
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


if __name__ == "__main__":
    unittest.main()
