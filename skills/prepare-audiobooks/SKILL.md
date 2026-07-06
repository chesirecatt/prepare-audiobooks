---
name: prepare-audiobooks
description: Audit, research, normalize, and verify multilingual audiobook libraries for Android players such as Sirin. Use for MP3 audiobook folders when the assistant needs to inspect structure and ID3 metadata, detect duplicates and ordering risks, organize one book per folder, apply localized author/title/series/track tags, add or validate cover art, build a non-destructive ready-to-copy library, or troubleshoot missing books and covers after import. Supports English, Simplified Chinese, Russian, Spanish, Brazilian Portuguese, German, Japanese, French, Polish, and Korean.
---

# Prepare Audiobooks

Prepare a separate verified library while preserving source audio. Prefer deterministic scripts for inventory and mutation; use external research only for uncertain bibliographic facts.

## Workflow

1. Inspect `pwd`, available space, directory structure, file extensions, and existing task context.
2. Run the read-only audit:

   `python scripts/audit_library.py /path/to/library`

3. Identify logical books, exact duplicates, nested folders, unsafe lexical ordering, missing tags, and missing/invalid APIC.
4. Research titles, authors, series, numbering, narrators, real book descriptions, and covers in the requested language. For unknown books, read [metadata-research.md](references/metadata-research.md) and run `research_metadata.py`. Distinguish the work, edition, and audio recording. Never infer a narrator or description.
5. Create a manifest following [manifest.md](references/manifest.md). Require an explicit supported `language` and localized metadata. Use a separate output directory; never rewrite the source library by default.
6. Preview and build:

   `python scripts/normalize_from_manifest.py manifest.json --check`

   `python scripts/normalize_from_manifest.py manifest.json`

7. Review downloaded covers visually. If no Russian cover exists, use a verified cover of the same original-language work only with user approval.
8. Re-run `audit_library.py` on the output. Require zero unreadable MP3s, complete core tags, sequential tracks, and valid APIC in every file.
9. Report source/output counts, excluded duplicates, folder convention, cover sources, verification results, and the exact directory to copy.

## Safety rules

- Treat source files as immutable unless the user explicitly authorizes in-place editing.
- Refuse to overwrite an existing output directory. Build through a temporary directory and publish only after verification.
- Hash copied MP3s before changing ID3. ID3 changes alter whole-file hashes, so verify audio readability and tags afterward.
- Do not delete suspected duplicates based only on names or sizes; prove equality with SHA-256.
- Do not invent titles, cycle numbers, narrators, or cover identity. Record unresolved fields as unknown.
- Keep one logical book per output folder. Flatten nested disc/part directories only after proving filename uniqueness or applying deterministic numbering.
- Use UTF-8 ID3v2.3 for broad Android compatibility. Preserve valid APIC unless replacing it deliberately.
- Keep task context updated after inventory, research, mutation, and final verification.
- Treat metadata research as genre-independent. Record unresolved books instead of selecting an ambiguous candidate.

## Multilingual library conventions

- Supported manifest locales: `en`, `zh-CN`, `ru`, `es-ES`, `pt-BR`, `de`, `ja`, `fr`, `pl`, and `ko`. Default to `ru` only for backward compatibility; prefer an explicit value.
- Folder with series: `Author - Series - NN - Book title`, using localized values from the manifest.
- Folder without series: `Author - Book title`.
- Localize `artist`, `album`, `title`, `genre`, series, generated track titles, cover description, and the real book description. Preserve a narrator's proper/stage name.
- Store author in `TPE1`, narrator in `TPE2`, book title in `TALB`, track title in `TIT2`, track `N/total` in `TRCK`, language in `TLAN`, series in `TIT1` plus `TXXX:SERIES`, series number in `TXXX:SERIES_PART`, bibliographic URL in `TXXX:METADATA_SOURCE`, and only the actual synopsis in `COMM:DESCRIPTION`.
- Never put audit text, narrator labels, or metadata-source labels into `COMM`; Sirin displays it as the book description.
- Use the locale-specific audiobook genre and generated `Part NNN` equivalent.

## Dependencies

Require Python 3, FFmpeg/ffprobe, and Mutagen. If Mutagen is absent, create a temporary virtual environment and install it there; do not pollute the library directory.
