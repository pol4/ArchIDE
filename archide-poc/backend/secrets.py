"""Secret detection for collected context (G1, ADR-0025).

Repository contents are sent to an external model, so a file that looks like it
carries a credential must not leave the host. The rule set is a compact adaptation
of the secretlint preset used by Repomix (AWS, GitHub/OpenAI/Slack/Google tokens,
private keys, database URLs and `KEY = value` assignments); it errs on the side of
excluding a file rather than leaking a secret.
"""
from __future__ import annotations

import re

RULES: list[tuple[str, re.Pattern]] = [
    ("aws-access-key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("private-key", re.compile(
        r"-----BEGIN(?: [A-Z0-9]+)* PRIVATE KEY-----|---- BEGIN [A-Z0-9 ]*PRIVATE KEY ----")),
    ("github-token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{36}\b|\bgithub_pat_[A-Za-z0-9_]{22,}\b")),
    ("openai-key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("slack-token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("google-api-key", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    ("db-url", re.compile(r"\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis|amqp)://[^\s:@/]+:[^\s@/]+@", re.I)),
    ("assigned-secret", re.compile(
        r"(?i)\b(?:password|passwd|secret|token|api[_-]?key|access[_-]?key|private[_-]?key)\b"
        r"\s*[:=]\s*['\"]?[A-Za-z0-9/+_\-]{16,}")),
]


def find(text: str) -> str | None:
    """The id of the first secret rule that matches, or ``None``."""
    for rule, pattern in RULES:
        if pattern.search(text or ""):
            return rule
    return None
