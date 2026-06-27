# Manifest schema

Use UTF-8 JSON. Paths are relative to `source_root` unless absolute.

```json
{
  "source_root": "/data/audiobooks",
  "output": "/data/sirin-ready",
  "books": [
    {
      "sources": ["Old folder/Part 1", "Old folder/Part 2"],
      "language": "en",
      "author": "Терри Пратчетт",
      "title": "Название книги",
      "series": "Плоский мир. Цикл",
      "series_part": 2,
      "narrator": "Александр Клюквин",
      "year": 2001,
      "isbn": "978-5-17-118366-0",
      "doi": "",
      "publisher": "Verified publisher",
      "work_url": "https://fantlab.ru/work123",
      "metadata_sources": ["https://search.rsl.ru/"],
      "description": "Verified synopsis in the selected language.",
      "cover": "/tmp/cover.jpg",
      "rename_tracks": false,
      "force_generated_titles": false
    }
  ]
}
```

## Fields

- `source_root`: existing source library; never modified.
- `output`: new destination; must not exist.
- `books`: explicit list of logical output books. Omit duplicates from this list only after SHA-256 confirmation.
- `sources`: files or directories. Directories are scanned recursively for MP3. Multiple sources are merged in listed order, then naturally sorted inside each source.
- `language`: one of `en`, `zh-CN`, `ru`, `es-ES`, `pt-BR`, `de`, `ja`, `fr`, `pl`, or `ko`. It controls generated track titles, genre, synopsis language, APIC description, and `TLAN`. The legacy default is `ru`.
- `author`, `title`: required strings localized for the selected language.
- `series`: optional localized series name.
- `series_part`: optional positive integer. Use only when confirmed.
- `narrator`: optional; do not infer.
- `year`: optional publication year of the work.
- `isbn`: optional verified ISBN-10/ISBN-13 of the matched edition; stored in `TXXX:ISBN`.
- `doi`: optional verified DOI; stored in `TXXX:DOI`.
- `publisher`: optional verified edition publisher; stored in `TPUB`.
- `description`: optional verified synopsis in the selected language. It becomes `COMM:DESCRIPTION` and may be displayed by Sirin. Leave it empty rather than inserting audit text or inventing content.
- `work_url`: optional bibliographic source stored separately in `TXXX:METADATA_SOURCE`; it is not written into the visible description.
- `metadata_sources`: optional additional verified source URLs stored in numbered `TXXX:METADATA_SOURCE_N` frames.
- `cover`: optional local JPEG/PNG/WebP. It is embedded only when a source MP3 has no APIC.
- `rename_tracks`: prefix destination filenames with `001 -`, `002 -`, etc. Enable for unsafe or colliding names.
- `force_generated_titles`: replace `TIT2` with the locale-specific equivalent of `Part NNN`; otherwise preserve any existing non-empty title and generate only when absent.

The output folder name is generated as:

- `Автор - Цикл - NN - Название` when both cycle and number exist;
- `Автор - Цикл - Название` when cycle exists without a confirmed number;
- `Автор - Название` otherwise.

Two recordings that would produce the same folder name require distinct Russian `folder_suffix` values such as ` (читает Олег Исаев)`.
