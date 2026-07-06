#!/usr/bin/env python3
"""Research book metadata without modifying audio files or choosing ambiguous matches."""

from __future__ import annotations

import argparse
import http.cookiejar
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

USER_AGENT = "prepare-audiobooks/0.6 (+https://github.com/)"


def clean_isbn(value: str) -> str:
    return re.sub(r"[^0-9Xx]", "", value).upper()


def valid_isbn(value: str) -> bool:
    value = clean_isbn(value)
    if len(value) == 10:
        if not re.fullmatch(r"\d{9}[\dX]", value):
            return False
        return sum((10 - i) * (10 if char == "X" else int(char)) for i, char in enumerate(value)) % 11 == 0
    if len(value) == 13 and value.isdigit():
        return sum(int(char) * (1 if i % 2 == 0 else 3) for i, char in enumerate(value)) % 10 == 0
    return False


def get_json(url: str, timeout: float) -> Any:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    last_error: OSError | None = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            last_error = error
            if error.code not in {429, 500, 502, 503, 504} or attempt == 2:
                raise
        except (urllib.error.URLError, TimeoutError) as error:
            last_error = error
            if attempt == 2:
                raise
        time.sleep(1 + attempt)
    raise RuntimeError(str(last_error))


def first(value: Any) -> str | None:
    if isinstance(value, list):
        value = value[0] if value else None
    return str(value).strip() if value not in (None, "") else None


def year(value: Any) -> int | None:
    match = re.search(r"\b(1[0-9]{3}|20[0-9]{2})\b", str(value or ""))
    return int(match.group(1)) if match else None


def candidate(provider: str, source_url: str, *, title: Any = None, authors: Any = None,
              publisher: Any = None, published: Any = None, description: Any = None,
              subjects: Any = None, cover_url: Any = None, identifiers: Any = None,
              match: str = "search") -> dict[str, Any]:
    if isinstance(authors, str):
        authors = [authors]
    return {
        "provider": provider,
        "match": match,
        "confidence": 1.0 if match in {"isbn", "doi"} else 0.65,
        "source_url": source_url,
        "title": first(title),
        "authors": [str(item) for item in (authors or [])],
        "publisher": first(publisher),
        "year": year(published),
        "description": first(description),
        "subjects": [str(item) for item in (subjects or [])[:20]],
        "cover_url": first(cover_url),
        "identifiers": identifiers or {},
    }


def openlibrary(isbn: str | None, title: str | None, author: str | None, timeout: float) -> list[dict[str, Any]]:
    if isbn:
        key = f"ISBN:{isbn}"
        url = "https://openlibrary.org/api/books?" + urllib.parse.urlencode({"bibkeys": key, "format": "json", "jscmd": "data"})
        item = get_json(url, timeout).get(key)
        if not item:
            return []
        return [candidate("open_library", item.get("url", url), title=item.get("title"),
                          authors=[x.get("name") for x in item.get("authors", [])],
                          publisher=[x.get("name") for x in item.get("publishers", [])],
                          published=item.get("publish_date"), subjects=[x.get("name") for x in item.get("subjects", [])],
                          cover_url=(item.get("cover") or {}).get("large"), identifiers=item.get("identifiers"), match="isbn")]
    query = {"title": title or "", "author": author or "", "limit": 5}
    url = "https://openlibrary.org/search.json?" + urllib.parse.urlencode(query)
    result = []
    for item in get_json(url, timeout).get("docs", [])[:5]:
        key = item.get("key", "")
        cover = f"https://covers.openlibrary.org/b/id/{item['cover_i']}-L.jpg" if item.get("cover_i") else None
        result.append(candidate("open_library", f"https://openlibrary.org{key}", title=item.get("title"),
                                authors=item.get("author_name"), publisher=item.get("publisher"),
                                published=item.get("first_publish_year"), subjects=item.get("subject"), cover_url=cover,
                                identifiers={"isbn": item.get("isbn", [])}, match="title_author"))
    return result


def google_books(isbn: str | None, title: str | None, author: str | None, timeout: float) -> list[dict[str, Any]]:
    query = f"isbn:{isbn}" if isbn else " ".join(x for x in (f'intitle:"{title}"' if title else "", f'inauthor:"{author}"' if author else "") if x)
    url = "https://www.googleapis.com/books/v1/volumes?" + urllib.parse.urlencode({"q": query, "maxResults": 5})
    result = []
    for item in get_json(url, timeout).get("items", [])[:5]:
        info = item.get("volumeInfo", {})
        identifiers = {x.get("type", "unknown").lower(): x.get("identifier") for x in info.get("industryIdentifiers", [])}
        result.append(candidate("google_books", info.get("infoLink", item.get("selfLink", url)), title=info.get("title"),
                                authors=info.get("authors"), publisher=info.get("publisher"), published=info.get("publishedDate"),
                                description=info.get("description"), subjects=info.get("categories"),
                                cover_url=(info.get("imageLinks") or {}).get("thumbnail"), identifiers=identifiers,
                                match="isbn" if isbn else "title_author"))
    return result


def crossref(doi: str, timeout: float) -> list[dict[str, Any]]:
    url = "https://api.crossref.org/works/" + urllib.parse.quote(doi, safe="")
    item = get_json(url, timeout).get("message", {})
    authors = [" ".join(x for x in (person.get("given", ""), person.get("family", "")) if x) for person in item.get("author", [])]
    dates = item.get("published-print") or item.get("published-online") or {}
    parts = dates.get("date-parts", [[]])
    return [candidate("crossref", item.get("URL", f"https://doi.org/{doi}"), title=item.get("title"), authors=authors,
                      publisher=item.get("publisher"), published=parts[0][0] if parts and parts[0] else None,
                      description=item.get("abstract"), subjects=item.get("subject"), identifiers={"doi": doi}, match="doi")]


def rsl_lookup(isbn: str | None, title: str | None, author: str | None) -> dict[str, Any]:
    terms = f"isbn:{isbn}" if isbn else " ".join(x for x in (author, title) if x)
    return {
        "provider": "rsl_catalog",
        "status": "manual_verification_required",
        "reason": "RSL catalogue link only; this is not a direct Russian Book Chamber API or licensed export.",
        "search_url": "https://search.rsl.ru/ru/search#q=" + urllib.parse.quote(terms),
    }


class RslResultsParser(HTMLParser):
    """Extract stable visible fields from RSL search-result HTML fragments."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.records: list[dict[str, str]] = []
        self.record: dict[str, str] | None = None
        self.stack: list[str] = []
        self.captures: list[tuple[str, int, list[str]]] = []

    def flush(self) -> None:
        if self.record and self.record.get("record_id"):
            self.records.append(self.record)
        self.record = None
        self.captures.clear()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        classes = set((values.get("class") or "").split())
        if tag == "div" and "search-container" in classes:
            self.flush()
            self.record = {"record_id": values.get("data-id") or ""}
        depth = len(self.stack) + 1
        if self.record is not None:
            field = None
            if "rsl-item-nocover-descr" in classes:
                field = "title"
            elif "js-item-authorinfo" in classes:
                field = "author"
            elif "js-item-maininfo" in classes:
                field = "bibliographic_description"
            if field:
                self.captures.append((field, depth, []))
            href = values.get("href") or ""
            if tag == "a" and href.startswith("/ru/record/"):
                self.record["record_url"] = "https://search.rsl.ru" + href
        self.stack.append(tag)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_data(self, data: str) -> None:
        for _, _, buffer in self.captures:
            buffer.append(data)

    def handle_endtag(self, tag: str) -> None:
        depth = len(self.stack)
        remaining = []
        for field, start_depth, buffer in self.captures:
            if start_depth == depth and self.record is not None:
                self.record[field] = " ".join("".join(buffer).split())
            else:
                remaining.append((field, start_depth, buffer))
        self.captures = remaining
        if self.stack:
            self.stack.pop()

    def close(self) -> None:
        super().close()
        self.flush()


def parse_rsl_results(content: str, isbn: str | None) -> list[dict[str, Any]]:
    parser = RslResultsParser()
    parser.feed(content)
    parser.close()
    result = []
    for item in parser.records:
        citation = item.get("bibliographic_description", "")
        published = year(citation)
        publisher_match = re.search(r"\s-\s[^.]*?\s:\s([^,.]+(?:,\s*[^,.]+)?),\s*(?:cop\.\s*)?\d{4}\b", citation)
        found_isbn = re.search(r"ISBN\s+([0-9Xx-]{10,20})", citation)
        normalized = clean_isbn(found_isbn.group(1)) if found_isbn else isbn
        record = candidate(
            "rsl_catalog",
            item.get("record_url", f"https://search.rsl.ru/ru/record/{item['record_id']}"),
            title=item.get("title"), authors=[item.get("author")] if item.get("author") else [],
            publisher=publisher_match.group(1) if publisher_match else None, published=published,
            identifiers={"isbn": normalized, "rsl_record": item["record_id"]},
            match="isbn" if isbn and normalized == isbn else "title_author",
        )
        record["bibliographic_description"] = citation
        result.append(record)
    return result


def rsl_search(isbn: str | None, title: str | None, author: str | None, timeout: float) -> tuple[list[dict[str, Any]], int]:
    terms = f"isbn:{isbn}" if isbn else " ".join(x for x in (author, title) if x)
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    landing_request = urllib.request.Request("https://search.rsl.ru/ru/search", headers={"User-Agent": USER_AGENT})
    with opener.open(landing_request, timeout=timeout) as response:
        landing = response.read().decode("utf-8", "replace")
    token_match = re.search(r'<meta\s+name="csrf-token"\s+content="([^"]+)"', landing)
    if not token_match:
        raise RuntimeError("RSL CSRF token not found; site layout changed")
    payload = urllib.parse.urlencode([
        ("_csrf", token_match.group(1)),
        ("SearchFilterForm[search]", terms),
        ("SearchFilterForm[updatedFields][]", "search"),
        ("SearchFilterForm[page]", "1"),
    ]).encode()
    request = urllib.request.Request(
        "https://search.rsl.ru/site/ajax-search?language=ru", data=payload,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json", "X-Requested-With": "XMLHttpRequest",
                 "Referer": "https://search.rsl.ru/ru/search"},
    )
    with opener.open(request, timeout=timeout) as response:
        data = json.load(response)
    if data.get("error"):
        raise RuntimeError(f"RSL search error: {data['error']}")
    return parse_rsl_results(str(data.get("content", "")), isbn), int(data.get("TotalHits", 0))


def research(args: argparse.Namespace) -> dict[str, Any]:
    isbn = clean_isbn(args.isbn) if args.isbn else None
    if isbn and not valid_isbn(isbn):
        raise ValueError(f"invalid ISBN checksum: {args.isbn}")
    if not any((isbn, args.doi, args.title)):
        raise ValueError("provide --isbn, --doi, or --title")
    providers: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    official = rsl_lookup(isbn, args.title, args.author)
    calls = [] if args.offline else [
        ("open_library", lambda: openlibrary(isbn, args.title, args.author, args.timeout)),
        ("google_books", lambda: google_books(isbn, args.title, args.author, args.timeout)),
    ]
    if args.doi and not args.offline:
        calls.append(("crossref", lambda: crossref(args.doi, args.timeout)))
    if args.rsl and not args.offline:
        calls.append(("rsl_catalog", lambda: rsl_search(isbn, args.title, args.author, args.timeout)))
    for name, call in calls:
        try:
            response = call()
            if name == "rsl_catalog":
                candidates, total_hits = response
                providers.extend(candidates)
                official.update({"status": "queried_experimental", "reason": "Experimental RSL browser adapter; not a direct RKP API/export.",
                                 "total_hits": total_hits, "parsed_candidates": len(candidates)})
            else:
                providers.extend(response)
        except (OSError, ValueError, KeyError, RuntimeError, json.JSONDecodeError, urllib.error.URLError) as error:
            errors.append({"provider": name, "error": str(error)})
    return {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "query": {"isbn": isbn, "doi": args.doi, "title": args.title, "author": args.author, "language": args.language},
        "official_catalogues": [official],
        "candidates": providers,
        "errors": errors,
        "decision": "manual_confirmation_required",
        "note": "ISBN/DOI identifies an edition or publication, not an audiobook recording. Verify narrator and audio release separately.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--isbn")
    parser.add_argument("--doi")
    parser.add_argument("--title")
    parser.add_argument("--author")
    parser.add_argument("--language", default="ru")
    parser.add_argument("--timeout", type=float, default=15)
    parser.add_argument("--offline", action="store_true", help="validate query and generate official catalogue links without network calls")
    parser.add_argument("--rsl", action="store_true", help="query the experimental RSL/Russian Book Chamber browser adapter")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = research(args)
    text = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(text, encoding="utf-8")
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
