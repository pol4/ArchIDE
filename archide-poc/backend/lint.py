"""G5/ADR-0045: lint rules and limits (stdlib).

Rules (stable codes, unified with ADR-0031 diagnostics):

- ``lint.secret`` — the file matches the secret detector (``backend/secrets.py``);
- ``lint.file_too_large`` — the file exceeds ``max_bytes``;
- ``lint.file_too_long`` — the file exceeds ``max_lines``.

Deterministic; no network. Reuses the shared secret detector (no duplicated rules).
"""
from __future__ import annotations

import os

from . import secrets as secrets_mod

SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build",
             ".mypy_cache", ".pytest_cache"}


def _line_count(text: str) -> int:
    if not text:
        return 0
    return text.count("\n") + (0 if text.endswith("\n") else 1)


def lint_text(text: str, path: str = "", max_bytes: int = 1_000_000,
              max_lines: int = 1000) -> list[dict]:
    """Lint one file's text; returns a list of diagnostic records."""
    issues: list[dict] = []
    rule = secrets_mod.find(text)
    if rule:
        issues.append({"code": "lint.secret", "severity": "error", "subject": path,
                       "message": f"possible secret ({rule})", "evidence": [path]})
    size = len(text.encode("utf-8"))
    if max_bytes and size > max_bytes:
        issues.append({"code": "lint.file_too_large", "severity": "warning", "subject": path,
                       "message": f"{size} bytes > {max_bytes}", "evidence": [path]})
    lines = _line_count(text)
    if max_lines and lines > max_lines:
        issues.append({"code": "lint.file_too_long", "severity": "warning", "subject": path,
                       "message": f"{lines} lines > {max_lines}", "evidence": [path]})
    return issues


def _iter_files(paths) -> list[str]:
    files: list[str] = []
    for root in paths:
        if os.path.isfile(root):
            files.append(root)
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
            files += [os.path.join(dirpath, name) for name in filenames]
    return sorted(files)


def lint_files(paths, max_bytes: int = 1_000_000, max_lines: int = 1000) -> dict:
    """Lint files/directories; returns ``{issues, summary}``."""
    issues: list[dict] = []
    checked = 0
    for path in _iter_files(paths):
        try:
            with open(path, "r", encoding="utf-8") as handle:
                text = handle.read()
        except (OSError, UnicodeDecodeError):
            continue
        checked += 1
        issues += lint_text(text, path, max_bytes, max_lines)
    return {"issues": issues, "summary": {
        "checked": checked, "issues": len(issues),
        "secrets": sum(1 for i in issues if i["code"] == "lint.secret"),
        "too_large": sum(1 for i in issues if i["code"] == "lint.file_too_large"),
        "too_long": sum(1 for i in issues if i["code"] == "lint.file_too_long"),
    }}
