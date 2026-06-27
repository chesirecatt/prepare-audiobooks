#!/usr/bin/env python3
"""Read-only MP3 audiobook library audit."""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
from collections import defaultdict
from pathlib import Path

try:
    from mutagen import File
    from mutagen.id3 import ID3
    from mutagen.mp3 import MP3
except ImportError:
    sys.exit("Mutagen is required: python -m pip install mutagen")


TAG_NAMES = ("title", "album", "artist", "tracknumber", "language")


def natural_key(path: Path) -> list[object]:
    return [int(part) if part.isdigit() else part.casefold() for part in re.split(r"(\d+)", path.name)]


def valid_image(data: bytes) -> bool:
    return (
        data.startswith(b"\xff\xd8\xff")
        or data.startswith(b"\x89PNG\r\n\x1a\n")
        or data.startswith((b"GIF87a", b"GIF89a"))
        or data.startswith(b"RIFF") and data[8:12] == b"WEBP"
    )


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--hash-duplicates", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()
    if not root.is_dir():
        parser.error(f"not a directory: {root}")

    files = sorted(root.rglob("*.mp3"), key=lambda path: natural_key(path.relative_to(root)))
    totals = defaultdict(int)
    groups: dict[str, dict[str, object]] = defaultdict(
        lambda: {
            "files": 0,
            "bytes": 0,
            "missing": defaultdict(int),
            "covers": 0,
            "bad_covers": 0,
            "errors": 0,
            "leaf_dirs": set(),
        }
    )
    sizes: dict[int, list[Path]] = defaultdict(list)

    for path in files:
        relative = path.relative_to(root)
        group = groups[relative.parts[0]]
        size = path.stat().st_size
        group["files"] += 1
        group["bytes"] += size
        group["leaf_dirs"].add(str(relative.parent))
        totals["files"] += 1
        totals["bytes"] += size
        sizes[size].append(path)
        try:
            audio = MP3(path)
            if audio.info.length <= 0 or audio.info.bitrate <= 0:
                raise ValueError("invalid duration or bitrate")
            easy = File(path, easy=True)
            if easy is None:
                raise ValueError("unsupported audio")
            for tag in TAG_NAMES:
                if not any(str(value).strip() for value in easy.get(tag, [])):
                    group["missing"][tag] += 1
                    totals[f"missing_{tag}"] += 1
            pictures = audio.tags.getall("APIC") if audio.tags is not None else []
            if pictures:
                group["covers"] += 1
                totals["covers"] += 1
                if not all(valid_image(picture.data) for picture in pictures):
                    group["bad_covers"] += 1
                    totals["bad_covers"] += 1
        except Exception as exc:
            group["errors"] += 1
            totals["errors"] += 1
            print(f"ERROR\t{relative}\t{exc}")

    print(
        f"SUMMARY files={totals['files']} bytes={totals['bytes']} errors={totals['errors']} "
        f"missing_title={totals['missing_title']} missing_album={totals['missing_album']} "
        f"missing_artist={totals['missing_artist']} missing_track={totals['missing_tracknumber']} "
        f"missing_language={totals['missing_language']} "
        f"files_with_cover={totals['covers']} bad_cover={totals['bad_covers']}"
    )
    for name in sorted(groups):
        group = groups[name]
        missing = group["missing"]
        print(
            f"GROUP\t{name}\tfiles={group['files']}\tbytes={group['bytes']}\tleaf_dirs={len(group['leaf_dirs'])}"
            f"\tmissing=T{missing['title']}/L{missing['album']}/A{missing['artist']}/N{missing['tracknumber']}/G{missing['language']}"
            f"\tcover={group['covers']}\tbad_cover={group['bad_covers']}\terrors={group['errors']}"
        )

    for directory in sorted({path.parent for path in files}):
        names = [path.name for path in directory.glob("*.mp3")]
        if sorted(names) != sorted(names, key=lambda value: natural_key(Path(value))):
            print(f"ORDER_RISK\t{directory.relative_to(root)}")

    candidate_groups = [paths for paths in sizes.values() if len(paths) > 1]
    print(f"DUPLICATE_SIZE_GROUPS {len(candidate_groups)}")
    if args.hash_duplicates:
        hashes: dict[str, list[Path]] = defaultdict(list)
        for paths in candidate_groups:
            for path in paths:
                hashes[sha256(path)].append(path)
        for digest, paths in hashes.items():
            if len(paths) > 1:
                print(f"EXACT_DUPLICATE\t{digest}\t" + "\t".join(str(path.relative_to(root)) for path in paths))
    return 1 if totals["errors"] or totals["bad_covers"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
