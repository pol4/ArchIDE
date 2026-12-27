"""Machine-readable diagnostics (G2, ADR-0031).

One envelope for findings from the **validator**, the **reviewer/reconciler** and the
**graph diff**, so a caller (UI, CI, an agent) reads them uniformly::

    {"code", "severity", "subject", "message", "evidence", "supported_fixes"}

``code`` values are **stable** rule ids (``RULE_CODES``) — safe to branch on. The helpers
below normalize each source's own shape without changing it (the sources keep their fields).
"""
from __future__ import annotations

RULE_CODES = frozenset({
    # review / reconcile
    "dangling_parent", "missing_evidence", "uncovered_requirement",
    "ungrounded_requirement", "doc_gap", "constraint",
    # validation
    "validation_error", "validation_warning",
    # graph diff
    "diff_missing_node", "diff_extra_node", "diff_requirement_uncovered",
    # temporal delta
    "delta_added", "delta_removed", "delta_changed", "delta_moved",
    # lint
    "lint.secret", "lint.file_too_large", "lint.file_too_long",
})

_REVIEW_SEVERITY = {
    "dangling_parent": "error",
    "missing_evidence": "warning",
    "uncovered_requirement": "warning",
    "ungrounded_requirement": "warning",
    "doc_gap": "warning",
    "constraint": "error",
}

_REVIEW_FIXES = {
    "dangling_parent": ["reparent"],
    "missing_evidence": ["add_evidence"],
    "uncovered_requirement": ["add_node"],
    "ungrounded_requirement": ["remove_node", "edit_node"],
    "doc_gap": ["add_node"],
}


def diagnostic(code: str, severity: str, subject, message: str = "",
               evidence=None, supported_fixes=None) -> dict:
    """Build one canonical diagnostic record (G2/ADR-0031)."""
    return {
        "code": code,
        "severity": severity,
        "subject": subject,
        "message": message or "",
        "evidence": list(evidence or []),
        "supported_fixes": list(supported_fixes or []),
    }


def from_review(report: dict) -> list[dict]:
    """Normalize ``review``/``reconcile`` issues into diagnostics."""
    issues = (report or {}).get("issues") or []
    proposals = (report or {}).get("proposals") or []
    fixes_by_subject: dict = {}
    for proposal in proposals:
        subject = (proposal.get("node") or {}).get("id") or proposal.get("id")
        if subject:
            fixes_by_subject.setdefault(subject, []).append(proposal.get("op") or "fix")
    out: list[dict] = []
    for issue in issues:
        kind = str(issue.get("kind") or "unknown")
        subject = issue.get("node")
        fixes = _REVIEW_FIXES.get(kind) or fixes_by_subject.get(subject) or []
        out.append(diagnostic(
            kind, str(issue.get("severity") or _REVIEW_SEVERITY.get(kind, "warning")),
            subject, issue.get("message", ""), issue.get("evidence"), fixes))
    return out


def from_validation(result: dict) -> list[dict]:
    """Normalize validator ``{errors, warnings}`` into diagnostics."""
    out: list[dict] = []
    for err in (result or {}).get("errors") or []:
        out.append(diagnostic("validation_error", "error", None, str(err)))
    for warn in (result or {}).get("warnings") or []:
        out.append(diagnostic("validation_warning", "warning", None, str(warn)))
    return out


def from_diff(diff: dict) -> list[dict]:
    """Normalize a ``graphdiff`` result into diagnostics."""
    out: list[dict] = []
    for item in (diff or {}).get("missing") or []:
        subject = item.get("id")
        label = item.get("name") or subject
        out.append(diagnostic(
            "diff_missing_node", "error" if item.get("in_scope") else "warning", subject,
            f"missing {item.get('type') or 'element'} {label}",
            [subject] if subject else [], ["implement", "add_node"]))
    for item in (diff or {}).get("extra") or []:
        subject = item.get("id")
        out.append(diagnostic(
            "diff_extra_node", "warning", subject,
            f"extra {item.get('type') or 'element'} {item.get('name') or subject}",
            [subject] if subject else [], ["remove_node"]))
    for rid in ((diff or {}).get("requirements") or {}).get("uncovered") or []:
        out.append(diagnostic(
            "diff_requirement_uncovered", "warning", rid,
            f"requirement {rid} is not covered", [rid], ["implement"]))
    return out


def from_delta(delta: dict) -> list[dict]:
    """Normalize a temporal ``graphdiff.delta`` result into diagnostics."""
    out: list[dict] = []
    for item in (delta or {}).get("added") or []:
        out.append(diagnostic("delta_added", "info", item.get("id"),
                              f"added {item.get('type') or 'element'} {item.get('name') or item.get('id')}",
                              [item.get("id")] if item.get("id") else []))
    for item in (delta or {}).get("removed") or []:
        out.append(diagnostic("delta_removed", "warning", item.get("id"),
                              f"removed {item.get('type') or 'element'} {item.get('name') or item.get('id')}",
                              [item.get("id")] if item.get("id") else []))
    for item in (delta or {}).get("changed") or []:
        out.append(diagnostic("delta_changed", "info", item.get("id"),
                              "changed: " + ", ".join(sorted((item.get("fields") or {}).keys())),
                              [item.get("id")] if item.get("id") else []))
    for item in (delta or {}).get("moved") or []:
        out.append(diagnostic("delta_moved", "info", item.get("id"),
                              f"moved {item.get('from')} -> {item.get('to')}",
                              [item.get("id")] if item.get("id") else []))
    return out


def federate(review: dict | None = None, validation: dict | None = None,
             diff: dict | None = None) -> list[dict]:
    """Merge diagnostics from the diff, the validator and the reviewer (stable order)."""
    out: list[dict] = []
    if diff is not None:
        out += from_diff(diff)
    if validation is not None:
        out += from_validation(validation)
    if review is not None:
        out += from_review(review)
    return out


def from_lint(result: dict) -> list[dict]:
    """Normalize ``backend.lint`` results into diagnostics (they already use the envelope)."""
    return [dict(issue) for issue in (result or {}).get("issues") or []]
