#!/usr/bin/env python3
"""Build a non-destructive Sirin library from an explicit JSON manifest."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

try:
    from mutagen import File
    from mutagen.id3 import APIC, COMM, ID3, ID3NoHeaderError, TALB, TCON, TDRC, TIT1, TIT2, TLAN, TPE1, TPE2, TPUB, TRCK, TXXX
    from mutagen.mp3 import MP3
except ImportError:
    sys.exit("Mutagen is required: python -m pip install mutagen")


LOCALES = {
    "en": {"id3": "eng", "part": "Part", "genre": "Audiobook", "cover": "Cover"},
    "zh-CN": {"id3": "zho", "part": "第{number:03d}部分", "genre": "有声书", "cover": "封面"},
    "ru": {"id3": "rus", "part": "Часть", "genre": "Аудиокнига", "cover": "Обложка"},
    "es-ES": {"id3": "spa", "part": "Parte", "genre": "Audiolibro", "cover": "Portada"},
    "pt-BR": {"id3": "por", "part": "Parte", "genre": "Audiolivro", "cover": "Capa"},
    "de": {"id3": "deu", "part": "Teil", "genre": "Hörbuch", "cover": "Titelbild"},
    "ja": {"id3": "jpn", "part": "パート", "genre": "オーディオブック", "cover": "表紙"},
    "fr": {"id3": "fra", "part": "Partie", "genre": "Livre audio", "cover": "Couverture"},
    "pl": {"id3": "pol", "part": "Część", "genre": "Audiobook", "cover": "Okładka"},
    "ko": {"id3": "kor", "part": "파트", "genre": "오디오북", "cover": "표지"},
}


def clean_isbn(value: object) -> str:
    return re.sub(r"[^0-9Xx]", "", str(value)).upper()


def valid_isbn(value: object) -> bool:
    normalized = clean_isbn(value)
    if len(normalized) == 10 and re.fullmatch(r"\d{9}[\dX]", normalized):
        return sum((10 - i) * (10 if char == "X" else int(char)) for i, char in enumerate(normalized)) % 11 == 0
    if len(normalized) == 13 and normalized.isdigit():
        return sum(int(char) * (1 if i % 2 == 0 else 3) for i, char in enumerate(normalized)) % 10 == 0
    return False


def natural_key(path: Path) -> list[object]:
    return [int(part) if part.isdigit() else part.casefold() for part in re.split(r"(\d+)", path.name)]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_id3(path: Path) -> ID3:
    try:
        return ID3(path)
    except ID3NoHeaderError:
        return ID3()


def folder_name(book: dict[str, object]) -> str:
    author = str(book["author"]).strip()
    title = str(book["title"]).strip()
    series = str(book.get("series", "")).strip()
    part = book.get("series_part")
    suffix = str(book.get("folder_suffix", ""))
    if series and part is not None:
        return f"{author} - {series} - {int(part):02d} - {title}{suffix}"
    if series:
        return f"{author} - {series} - {title}{suffix}"
    return f"{author} - {title}{suffix}"


def source_files(root: Path, entries: list[str]) -> list[Path]:
    result: list[Path] = []
    for entry in entries:
        path = Path(entry)
        path = path if path.is_absolute() else root / path
        if path.is_file() and path.suffix.casefold() == ".mp3":
            result.append(path)
        elif path.is_dir():
            result.extend(sorted(path.rglob("*.mp3"), key=natural_key))
        else:
            raise FileNotFoundError(path)
    if not result:
        raise RuntimeError(f"no MP3 files found in {entries}")
    if len(result) != len(set(result)):
        raise RuntimeError(f"overlapping sources: {entries}")
    return result


def supported_cover(data: bytes) -> bool:
    return (
        data.startswith(b"\xff\xd8\xff")
        or data.startswith(b"\x89PNG\r\n\x1a\n")
        or (data.startswith(b"RIFF") and data[8:12] == b"WEBP")
    )


def cover_path(root: Path, book: dict[str, object]) -> Path | None:
    cover = book.get("cover")
    if not cover:
        return None
    path = Path(str(cover)).expanduser()
    return path if path.is_absolute() else root / path


def has_embedded_cover(path: Path) -> bool:
    return bool(load_id3(path).getall("APIC"))


def check_cover_coverage(root: Path, book: dict[str, object], files: list[Path]) -> None:
    """Guarantee every output file will end up with a cover before any copying starts."""
    cover = cover_path(root, book)
    if cover is not None:
        if not cover.is_file():
            raise FileNotFoundError(f"cover not found: {cover}")
        if not supported_cover(cover.read_bytes()[:16]):
            raise RuntimeError(f"unsupported cover: {cover}")
        return
    missing = [path for path in files if not has_embedded_cover(path)]
    if missing:
        raise RuntimeError(
            f"{folder_name(book)}: {len(missing)} of {len(files)} source file(s) have no embedded cover "
            f"and the manifest sets no book-level 'cover'"
        )


def jpeg_cover(path: Path) -> bytes:
    data = path.read_bytes()
    if data.startswith(b"\xff\xd8\xff"):
        return data
    if not supported_cover(data):
        raise RuntimeError(f"unsupported cover: {path}")
    converted = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", "pipe:0", "-frames:v", "1", "-f", "image2pipe", "-vcodec", "mjpeg", "pipe:1"],
        input=data,
        capture_output=True,
        check=True,
    ).stdout
    if not converted.startswith(b"\xff\xd8\xff"):
        raise RuntimeError(f"cover conversion failed: {path}")
    return converted


def generated_track_title(language: str, number: int) -> str:
    part = str(LOCALES[language]["part"])
    if "{number" in part:
        return part.format(number=number)
    return f"{part} {number:03d}"


def track_title(path: Path, number: int, force: bool, language: str) -> str:
    easy = File(path, easy=True)
    value = "" if easy is None else " ".join(easy.get("title", [])).strip()
    if not force and value:
        return value
    return generated_track_title(language, number)


def validate_manifest(data: dict[str, object]) -> tuple[Path, Path, list[dict[str, object]]]:
    root = Path(str(data["source_root"])).expanduser().resolve()
    output = Path(str(data["output"])).expanduser().resolve()
    books = data.get("books")
    if not root.is_dir() or not isinstance(books, list) or not books:
        raise RuntimeError("source_root must exist and books must be a non-empty list")
    required = {"sources", "author", "title"}
    names: set[str] = set()
    for book in books:
        if not isinstance(book, dict) or not required.issubset(book):
            raise RuntimeError(f"invalid book entry: {book}")
        if not isinstance(book["sources"], list) or not book["sources"]:
            raise RuntimeError("book.sources must be a non-empty list")
        language = str(book.get("language", "ru"))
        if language not in LOCALES:
            raise RuntimeError(f"unsupported language {language!r}; choose one of {', '.join(LOCALES)}")
        name = folder_name(book)
        if name in names:
            raise RuntimeError(f"duplicate output folder: {name}")
        names.add(name)
        part = book.get("series_part")
        if part is not None and int(part) < 1:
            raise RuntimeError(f"invalid series_part in {name}")
        if book.get("isbn") and not valid_isbn(book["isbn"]):
            raise RuntimeError(f"invalid ISBN checksum in {name}")
        metadata_sources = book.get("metadata_sources", [])
        if not isinstance(metadata_sources, list) or any(not str(url).startswith(("https://", "http://")) for url in metadata_sources):
            raise RuntimeError(f"metadata_sources must be a list of URLs in {name}")
    return root, output, books


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    data = json.loads(args.manifest.read_text(encoding="utf-8"))
    root, output, books = validate_manifest(data)
    temp = output.with_name(output.name + ".tmp")
    if output.exists() or temp.exists():
        raise RuntimeError(f"refusing to overwrite {output} or {temp}")

    plan: list[tuple[dict[str, object], list[Path]]] = []
    total = 0
    for book in books:
        files = source_files(root, book["sources"])
        check_cover_coverage(root, book, files)
        plan.append((book, files))
        total += len(files)
        print(f"PLAN\t{folder_name(book)}\t{len(files)} MP3")
    print(f"SUMMARY\tbooks={len(plan)}\tmp3={total}\toutput={output}")
    if args.check:
        return 0

    temp.mkdir(parents=True)
    copied: list[tuple[Path, Path]] = []
    try:
        for book, files in plan:
            destination_dir = temp / folder_name(book)
            destination_dir.mkdir()
            language = str(book.get("language", "ru"))
            locale = LOCALES[language]
            rename = bool(book.get("rename_tracks", False))
            seen: set[str] = set()
            destinations: list[Path] = []
            for number, source in enumerate(files, start=1):
                name = f"{number:03d} - {source.name}" if rename else source.name
                if name.casefold() in seen:
                    raise RuntimeError(f"filename collision in {destination_dir.name}: {name}")
                seen.add(name.casefold())
                destination = destination_dir / name
                shutil.copy2(source, destination)
                if source.stat().st_size != destination.stat().st_size or sha256(source) != sha256(destination):
                    raise RuntimeError(f"copy verification failed: {source}")
                copied.append((source, destination))
                destinations.append(destination)

            cover_data: bytes | None = None
            source_cover = cover_path(root, book)
            if source_cover is not None:
                cover_data = jpeg_cover(source_cover)
                (destination_dir / f"{locale['cover']}.jpg").write_bytes(cover_data)

            total_tracks = len(destinations)
            for number, destination in enumerate(destinations, start=1):
                old_title = track_title(destination, number, bool(book.get("force_generated_titles", False)), language)
                old_tags = load_id3(destination)
                pictures = old_tags.getall("APIC")
                old_tags.delete(destination, delete_v1=True, delete_v2=True)
                tags = ID3()
                if pictures:
                    for picture in pictures:
                        tags.add(picture)
                elif cover_data:
                    tags.add(APIC(encoding=3, mime="image/jpeg", type=3, desc=str(locale["cover"]), data=cover_data))
                tags.add(TIT2(encoding=3, text=old_title))
                tags.add(TALB(encoding=3, text=str(book["title"])))
                tags.add(TPE1(encoding=3, text=str(book["author"])))
                narrator = str(book.get("narrator", "")).strip()
                if narrator:
                    tags.add(TPE2(encoding=3, text=narrator))
                tags.add(TRCK(encoding=3, text=f"{number}/{total_tracks}"))
                tags.add(TCON(encoding=3, text=str(locale["genre"])))
                tags.add(TLAN(encoding=3, text=str(locale["id3"])))
                if book.get("year"):
                    tags.add(TDRC(encoding=3, text=str(int(book["year"]))))
                if book.get("publisher"):
                    tags.add(TPUB(encoding=3, text=str(book["publisher"])))
                if book.get("isbn"):
                    tags.add(TXXX(encoding=3, desc="ISBN", text=clean_isbn(book["isbn"])))
                if book.get("doi"):
                    tags.add(TXXX(encoding=3, desc="DOI", text=str(book["doi"])))
                series = str(book.get("series", "")).strip()
                if series:
                    tags.add(TIT1(encoding=3, text=series))
                    tags.add(TXXX(encoding=3, desc="SERIES", text=series))
                if book.get("series_part") is not None:
                    tags.add(TXXX(encoding=3, desc="SERIES_PART", text=str(int(book["series_part"]))))
                description = str(book.get("description", "")).strip()
                if description:
                    tags.add(COMM(encoding=3, lang=str(locale["id3"]), desc="DESCRIPTION", text=description))
                if book.get("work_url"):
                    tags.add(TXXX(encoding=3, desc="METADATA_SOURCE", text=str(book["work_url"])))
                for index, source_url in enumerate(book.get("metadata_sources", []), start=1):
                    tags.add(TXXX(encoding=3, desc=f"METADATA_SOURCE_{index}", text=str(source_url)))
                tags.save(destination, v1=0, v2_version=3)
                check = MP3(destination)
                if check.info.length <= 0 or not check.tags or not check.tags.getall("APIC"):
                    raise RuntimeError(f"post-tag verification failed: {destination}")
        temp.rename(output)
    except Exception:
        shutil.rmtree(temp, ignore_errors=True)
        raise
    print(f"DONE\tbooks={len(plan)}\tmp3={len(copied)}\toutput={output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
