# ChangelogCheck

**Read-only linting for release notes.** Validate a documented subset of
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) Markdown using Python
3.10+ and only the standard library.

## Install

```sh
python -m pip install git+https://github.com/borayeim-blip/changelogcheck.git
changelogcheck --version
```

From a local checkout: `python -m pip install .`.

## Usage

```sh
changelogcheck
changelogcheck examples/CHANGELOG.md
changelogcheck examples/CHANGELOG.md --json
```

With no path, checks `CHANGELOG.md` in the current directory.
A valid document looks like:

```markdown
# Changelog

## [Unreleased]

### Added

- A planned improvement.

## [1.2.0] - 2026-12-01

### Fixed

- A release fix.
```

## Checked conventions

- One exact `# Changelog` title, followed by release sections.
- At least one level-two release or Unreleased section. Optional Unreleased
  must occur once and first. Brackets around names are optional.
- Release headings use `## [VERSION] - YYYY-MM-DD` (or bare VERSION),
  with strict SemVer 2.0 (up to 512 characters), unique version strings
  and valid calendar dates in newest-first order. Equal dates are allowed.
  Version precedence itself is not enforced, allowing maintenance releases.
- Level-three headings within sections must be one of Added, Changed,
  Deprecated, Removed, Fixed or Security, at most once each per section.
- Fenced code blocks using backticks or tildes are ignored; unclosed fences
  are flagged. Plain Markdown body text, reference-link definitions and
  deeper headings are not checked. Inline links inside release headings,
  Setext-style titles, HTML blocks, nested/list headings, and other
  full Markdown parser features are not supported by this intentionally
  narrow checker. It does not check bullet content, URLs, or actual releases.

The input is UTF-8 (optional BOM), capped at 2 MiB. Diagnostics include
line numbers and fixed issue codes/messages without showing source text.
Line 0 means a document-wide issue. Up to 100 issues are shown while the
total is retained. No files are edited, no network calls are made, and
nothing is published.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Changelog passed |
| 1 | Changelog issues found |
| 2 | Invalid arguments, I/O, encoding or input limit error |

## Development

```sh
python -m pip install .
python -m unittest discover -s tests -v
```

MIT © YEIM BORA.
