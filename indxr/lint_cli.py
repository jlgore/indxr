"""
CLI for indxr lint - validate index tags before PDF generation.

Usage:
    python -m indxr.lint_cli path/to/Book*.md
    python -m indxr.lint_cli --json path/to/index/
    python -m indxr.lint_cli --no-info path/to/Book*.md
"""

import sys
import glob
from pathlib import Path

from .lint import IndexLinter


def main():
    import argparse

    parser = argparse.ArgumentParser(
        description="Lint indxr index files for tag quality issues"
    )
    parser.add_argument(
        "paths",
        nargs="+",
        help="Index markdown files or directories containing them"
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output JSON report instead of text"
    )
    parser.add_argument(
        "--no-info",
        action="store_true",
        help="Suppress info-level messages (tag families)"
    )
    parser.add_argument(
        "--file-pattern",
        default="*.md",
        help="Glob pattern when scanning directories (default: *.md)"
    )
    parser.add_argument(
        "--allow-words",
        nargs="*",
        default=[],
        help="Extra words to add to the spellcheck allow list"
    )

    args = parser.parse_args()

    # Resolve file list
    files: list[Path] = []
    for p in args.paths:
        path = Path(p)
        if path.is_dir():
            files.extend(sorted(path.rglob(args.file_pattern)))
        elif path.is_file():
            files.append(path)
        else:
            # Try glob expansion
            expanded = glob.glob(p)
            files.extend(Path(f) for f in sorted(expanded) if Path(f).is_file())

    if not files:
        print(f"No files found for: {args.paths}", file=sys.stderr)
        sys.exit(1)

    # Lint
    extra = set(w.lower() for w in args.allow_words) if args.allow_words else None
    linter = IndexLinter(extra_allow=extra)

    for f in files:
        count = linter.ingest_file(str(f))
        if not args.json:
            print(f"  Parsed {f.name}: {count} entries")

    linter.check_all()

    if args.json:
        print(linter.report_json())
    else:
        print(linter.report(show_info=not args.no_info))

    # Exit code: 1 if errors, 0 otherwise
    errors = [i for i in linter.issues if i.level == "error"]
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
