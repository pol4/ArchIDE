"""Input processors (G1, ADR-0028).

A processor maps a file-path pattern to an external command run with the file's
content on **stdin**; its stdout replaces the content. This delegates rendering
(Helm templates) and conversion (``.docx``/``.pdf`` -> text) to external tools
instead of reimplementing them in the core. Off by default (``context.processors``):
the mechanism only runs commands the operator configured.
"""
from __future__ import annotations

import os
import shlex
import subprocess

from .context import _match


def _first_spec(path: str, specs: list[dict]) -> dict | None:
    for spec in specs or []:
        pattern = str(spec.get("match") or "").strip()
        if pattern and _match(path, pattern):
            return spec
    return None


def _error(path: str, reason: str, on_error: str, report: dict,
           out: list[tuple[str, str]], content: str) -> None:
    if on_error == "skip":
        report.setdefault("processor_skipped", []).append(path)
        return
    if on_error == "keep":
        out.append((path, content))
        return
    raise RuntimeError(f"processor failed for {path}: {reason}")


def apply(files, specs, report: dict | None = None):
    """Transform ``(path, content)`` pairs matching a processor spec.

    Spec: ``{"match": glob, "command": str, "timeout": sec, "on_error": mode}`` with
    ``on_error`` in ``{"fail","keep","skip"}`` (default ``"fail"``). Returns the
    transformed ``files`` and the ``report`` (``processed`` / ``processor_skipped``).
    """
    report = report if report is not None else {}
    specs = specs or []
    if not specs:
        return list(files), report
    out: list[tuple[str, str]] = []
    for path, content in files:
        spec = _first_spec(path, specs)
        if spec is None:
            out.append((path, content))
            continue
        command = shlex.split(str(spec.get("command") or ""))
        timeout = float(spec.get("timeout", 30) or 30)
        on_error = str(spec.get("on_error", "fail") or "fail").lower()
        if not command:
            _error(path, "empty command", on_error, report, out, content)
            continue
        try:
            proc = subprocess.run(
                command, input=content, capture_output=True, text=True,
                timeout=timeout, env={**os.environ, "ARCHIDE_FILE": path},
            )
        except subprocess.TimeoutExpired:
            _error(path, f"timeout after {timeout:g}s", on_error, report, out, content)
            continue
        except OSError as exc:
            _error(path, f"not runnable: {exc}", on_error, report, out, content)
            continue
        if proc.returncode != 0:
            _error(path, f"exit {proc.returncode}", on_error, report, out, content)
            continue
        out.append((path, proc.stdout))
        report.setdefault("processed", []).append(path)
    return out, report
