# Prepare Audiobooks

[Русская версия](README.md)

A Codex plugin for auditing MP3 audiobooks and safely preparing them for Sirin and other Android audiobook players.

## Features

- validates MP3 readability, ID3 metadata, and embedded APIC cover art;
- reports missing tags, nested layouts, and unsafe lexical track ordering;
- finds exact duplicates with SHA-256 confirmation;
- builds a separate normalized library without modifying source files;
- supports Russian authors, titles, series names, book numbers, and track names;
- localizes ID3 helper text for ten Steam languages;
- uses the folder pattern `Author - Series - NN - Book title`;
- converts PNG/WebP cover art to JPEG with FFmpeg;
- verifies copied files before changing ID3 metadata;
- researches any genre by ISBN, DOI, title, and author;
- returns Open Library, Google Books, Crossref candidates and an RSL/Russian Book Chamber search link.

## Requirements

- Python 3.10 or newer;
- [Mutagen](https://mutagen.readthedocs.io/);
- FFmpeg and ffprobe available in `PATH`.

## Supported languages

The set follows the top ten languages in the [official Steam Hardware & Software Survey](https://store.steampowered.com/hwsurvey?platform=combined), captured for version 0.2.0 in June 2026:

- English (`en`);
- Simplified Chinese (`zh-CN`);
- Russian (`ru`);
- Spanish — Spain (`es-ES`);
- Portuguese — Brazil (`pt-BR`);
- German (`de`);
- Japanese (`ja`);
- French (`fr`);
- Polish (`pl`);
- Korean (`ko`).

The manifest's `language` field controls `TLAN`, genre, generated track titles, synopsis language, and cover descriptions. Author, title, series, and `description` values must already be localized. Sirin displays `COMM` as the book description, so the bibliographic URL is stored separately in `TXXX:METADATA_SOURCE`.

Steam rankings change over time. Version 0.2.0 uses a fixed locale set and does not modify it automatically.

Install the Python dependency in a virtual environment:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

## Install

This repository is both a Codex plugin and a Claude Code plugin. The payload is shared (`skills/prepare-audiobooks` with `SKILL.md`, scripts, and references); only the manifests differ: `.codex-plugin/` for Codex and `.claude-plugin/` for Claude Code.

### Codex

After cloning, add the plugin through a configured local marketplace, or copy `skills/prepare-audiobooks` into a Codex skills directory. For repository-scoped use:

```bash
mkdir -p .agents/skills
cp -a skills/prepare-audiobooks .agents/skills/
```

Start a new Codex session and invoke `$prepare-audiobooks`.

### Claude Code

Through a marketplace (recommended):

```
/plugin marketplace add chesirecatt/prepare-audiobooks
/plugin install prepare-audiobooks@chesirecatt-audiobooks
```

Or copy the skill into your personal directory manually:

```bash
mkdir -p ~/.claude/skills
cp -a skills/prepare-audiobooks ~/.claude/skills/
```

Start a new session and invoke `/prepare-audiobooks`, or let Claude load the skill automatically based on its description.

## Script usage

Metadata research is read-only and never auto-selects a candidate:

```bash
.venv/bin/python skills/prepare-audiobooks/scripts/research_metadata.py \
  --isbn 978-5-17-118366-0 --rsl --output metadata.json
```

`--rsl` enables an experimental browser adapter that creates an anonymous CSRF session, performs read-only search, and parses visible RSL catalogue cards. It is not a direct Russian Book Chamber API or licensed export. The internal endpoint and HTML are undocumented, so candidates still require manual confirmation.

Run a read-only audit:

```bash
.venv/bin/python skills/prepare-audiobooks/scripts/audit_library.py /path/to/audiobooks
```

Hash same-size files to prove exact duplicates:

```bash
.venv/bin/python skills/prepare-audiobooks/scripts/audit_library.py \
  /path/to/audiobooks --hash-duplicates
```

Copy `manifest.example.json`, fill in verified metadata, and preview the plan:

```bash
.venv/bin/python skills/prepare-audiobooks/scripts/normalize_from_manifest.py \
  manifest.json --check
```

Build the new library after reviewing the plan:

```bash
.venv/bin/python skills/prepare-audiobooks/scripts/normalize_from_manifest.py \
  manifest.json
```

The builder refuses to overwrite an existing output directory. Source MP3 files remain unchanged.

## Limitations

- automation currently targets MP3 and ID3;
- discovered bibliographic details, cover identity, and series numbering require human verification;
- bibliographic metadata is not translated automatically;
- the script does not download cover art: provide a verified local file through `cover`;
- it does not fully decode every audio stream;
- SHA-256 verification can take substantial time on large libraries.

## Privacy and copyright

Do not publish manifests containing private paths, audiobook files, or cover art without the rights holder's permission. Users are responsible for the legality of their source media, metadata, and images.

## Development and validation

```bash
python3 -m unittest discover -s tests -v
python3 -m py_compile skills/prepare-audiobooks/scripts/*.py
```

## License

The code is released under the MIT License. The license does not apply to audiobook files, metadata, or cover art processed by the plugin.
