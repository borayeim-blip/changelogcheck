"""Offline validator for a documented Keep a Changelog-style subset."""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
from datetime import date
import json
from pathlib import Path
import re
import sys

from . import __version__

MAX_INPUT = 2 * 1024 * 1024
MAX_ERRORS = 100
CATEGORIES = {"Added", "Changed", "Deprecated", "Removed", "Fixed", "Security"}
ATX = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]+(.*)|$)")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
RELEASE = re.compile(r"(?:\[([^\[\]]+)\]|([^\s\[\]]+)) - ([0-9]{4}-[0-9]{2}-[0-9]{2})", re.ASCII)
SEMVER = re.compile(
    r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"
    r"(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
    r"(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?",
    re.ASCII,
)


@dataclass(frozen=True)
class Issue:
    line: int
    code: str
    message: str


def valid_semver(version: str) -> bool:
    if len(version) > 512:
        return False
    match = SEMVER.fullmatch(version)
    if match is None:
        return False
    pre = match.group(1)
    return not pre or all(
        not (part.isdecimal() and len(part) > 1 and part.startswith("0"))
        for part in pre.split(".")
    )


def read_input(path: Path) -> str:
    with path.open("rb") as stream:
        data = stream.read(MAX_INPUT + 1)
    if len(data) > MAX_INPUT:
        raise ValueError("input exceeds 2 MiB")
    try:
        return data.decode("utf-8-sig", errors="strict")
    except UnicodeError as exc:
        raise ValueError("input is not valid UTF-8") from exc


def validate(text: str) -> dict:
    issues: list[Issue] = []
    total = 0
    title = False
    sections = 0
    releases = 0
    unreleased = False
    active_section = False
    seen: set[str] = set()
    categories: set[str] = set()
    previous_date = None
    fence = None

    def error(line: int, code: str, message: str) -> None:
        nonlocal total
        total += 1
        if len(issues) < MAX_ERRORS:
            issues.append(Issue(line, code, message))

    for line, raw in enumerate(text.splitlines(), 1):
        match_fence = FENCE.fullmatch(raw)
        if fence is not None:
            if match_fence and match_fence[1][0] == fence[0] and len(match_fence[1]) >= len(fence) and not match_fence[2].strip():
                fence = None
            continue
        if match_fence:
            fence = match_fence[1]
            continue
        heading = ATX.fullmatch(raw)
        if heading is None:
            continue
        level = len(heading[1])
        label = re.sub(r"[ \t]+#+[ \t]*$", "", (heading[2] or "").strip())
        if level == 1:
            if title or sections:
                error(line, "title-order", "one Changelog title must precede release sections")
            elif label != "Changelog":
                error(line, "title", "expected a level-one Changelog title")
            else:
                title = True
            continue
        if level == 2:
            if not title:
                error(line, "missing-title", "release section precedes Changelog title")
            sections += 1
            active_section = False
            categories.clear()
            if label in ("Unreleased", "[Unreleased]"):
                if unreleased or sections != 1:
                    error(line, "unreleased-order", "Unreleased must be unique and first")
                unreleased = True
                active_section = True
                continue
            release = RELEASE.fullmatch(label)
            if release is None:
                error(line, "release-heading", "expected a SemVer release and YYYY-MM-DD date")
                continue
            version = release[1] or release[2]
            if not valid_semver(version):
                error(line, "semver", "release version is not strict SemVer 2.0 (maximum 512 characters)")
            elif version in seen:
                error(line, "duplicate-version", "release version appears more than once")
            else:
                seen.add(version)
            try:
                current_date = date.fromisoformat(release[3])
            except ValueError:
                error(line, "date", "release date is not a valid calendar date")
            else:
                if previous_date is not None and current_date > previous_date:
                    error(line, "date-order", "release dates must be in newest-first order")
                previous_date = current_date
            active_section = True
            releases += 1
        elif level == 3:
            if not active_section:
                error(line, "category-order", "change category must follow a release or Unreleased")
            if label not in CATEGORIES:
                error(line, "category", "expected Added, Changed, Deprecated, Removed, Fixed or Security")
            elif label in categories:
                error(line, "duplicate-category", "change category is repeated within the release")
            else:
                categories.add(label)
    if fence is not None:
        error(0, "unclosed-fence", "fenced code block is not closed")
    if not title:
        error(0, "missing-title", "missing level-one Changelog title")
    if not sections:
        error(0, "missing-release", "at least one Unreleased or version release section is required")
    return {"valid": total == 0, "releases": releases, "unreleased": unreleased,
            "error_count": total, "issues_truncated": total > len(issues),
            "issues": [asdict(issue) for issue in issues]}


class SafeParser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "ChangelogCheck: invalid arguments; see --help.\n")


def main(argv: list[str] | None = None) -> int:
    parser = SafeParser(prog="changelogcheck", description="Check Keep a Changelog-style Markdown")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("path", nargs="?", type=Path, default=Path("CHANGELOG.md"))
    parser.add_argument("--json", action="store_true", help="Machine-readable diagnostics")
    args = parser.parse_args(argv)
    try:
        text = read_input(args.path)
    except ValueError as exc:
        print(f"ChangelogCheck: {exc}", file=sys.stderr)
        return 2
    except OSError:
        print("ChangelogCheck: cannot read input file.", file=sys.stderr)
        return 2
    report = validate(text)
    if args.json:
        print(json.dumps(report, indent=2))
    elif report["valid"]:
        print(f"Valid changelog ({report['releases']} release headings).")
    else:
        for issue in report["issues"]:
            where = f"Line {issue['line']}" if issue["line"] else "Document"
            print(f"{where}: [{issue['code']}] {issue['message']}")
        print(f"{report['error_count']} issue(s)." + (" Further issues omitted." if report["issues_truncated"] else ""))
    return 0 if report["valid"] else 1
