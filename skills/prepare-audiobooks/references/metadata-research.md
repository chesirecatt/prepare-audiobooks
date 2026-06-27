# Metadata research

Research is genre-independent. Prefer exact identifiers, preserve provenance, and require confirmation before copying a candidate into the manifest.

## Provider order

1. Validate ISBN-10/ISBN-13 and query the official national catalogue for the edition.
2. For Russian or Russian-language editions, verify the RSL/Russian Book Chamber catalogue first. Its public website has no documented API; use the generated catalogue search link or a licensed RKP export. Do not depend on undocumented AJAX endpoints.
3. Query Open Library and Google Books for ISBN or exact title plus author.
4. Query Crossref when a DOI exists.
5. If identifiers are absent, compare exact author, title, publisher, language, and year across multiple sources.

Run:

`python scripts/research_metadata.py --isbn 978-5-17-118366-0 --output metadata.json`

or:

`python scripts/research_metadata.py --title "Book title" --author "Author" --language ru --output metadata.json`

Use `--offline` to validate identifiers and generate the RSL search link without network access.

Use `--rsl` to enable the experimental read-only RSL browser adapter. It creates a CSRF-bound anonymous session, calls the website's internal search endpoint, and parses visible catalogue cards. Treat this integration as unstable because the endpoint and HTML are undocumented. It queries the RSL catalogue, not a direct Russian Book Chamber API or licensed RKP dataset.

## Acceptance rules

- ISBN identifies an edition, not the abstract work or a particular audiobook recording.
- Verify narrator, audio publisher, release date, and duration separately.
- An ISBN/DOI match has identifier-level confidence, but fields can still describe another format or language edition.
- A title/author candidate is never auto-selected.
- Confirm descriptions and cover identity from their source pages. A catalogue record may legitimately contain neither.
- Store confirmed `isbn`, `doi`, `publisher`, `description`, `cover`, `work_url`, and `metadata_sources` in the manifest. Keep unresolved fields empty.
