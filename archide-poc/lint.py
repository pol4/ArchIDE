"""G5/ADR-0045: ArchIDE lint CLI — secrets, file size and file length limits.

Usage::

    python3 archide-poc/lint.py src app.py --max-bytes 200000 --max-lines 800 --json lint.json

Exits 1 when there are findings, 0 when clean.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from backend import lint as lint_mod  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="ArchIDE lint (secrets / size / length)")
    parser.add_argument("paths", nargs="+", help="files or directories to lint")
    parser.add_argument("--max-bytes", type=int, default=1_000_000, dest="max_bytes")
    parser.add_argument("--max-lines", type=int, default=1000, dest="max_lines")
    parser.add_argument("--json", dest="out", default=None, help="write the full report here")
    args = parser.parse_args(argv)

    result = lint_mod.lint_files(args.paths, args.max_bytes, args.max_lines)
    for issue in result["issues"]:
        print(f'{issue["severity"]}: {issue["code"]} {issue["subject"]}: {issue["message"]}')
    print("summary:", json.dumps(result["summary"], ensure_ascii=False))
    if args.out:
        with open(args.out, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 1 if result["issues"] else 0


if __name__ == "__main__":
    sys.exit(main())
