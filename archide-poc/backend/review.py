"""Agent reviewer and reconciler (Ф4.9/Ф4.10).

The reviewer observes the model (validation-independent integrity + constraints +
coverage) and **proposes fixes**. The reconciler runs that loop and can apply the
proposals, reporting convergence (divergences before → after).
"""
from __future__ import annotations

from . import analysis, constraints
from . import diagnostics
from . import edit as edit_mod
from .docs import _norm, _tokens


def _doc_issues(graph: dict, docs: dict | None) -> tuple[list[dict], list[dict]]:
    """Discrepancies between the model and the project's documents (C11, RAG-grounded).

    * ``ungrounded_requirement`` — a model ``Requirement`` no document chunk supports;
    * ``doc_gap`` — a requirement the documents state but the model is missing (proposed
      as an ``add_node`` so ``reconcile`` can close the gap).
    """
    issues: list[dict] = []
    proposals: list[dict] = []
    chunks = [c for c in (docs or {}).get("chunks") or [] if isinstance(c, dict)]
    requirements = [r for r in (docs or {}).get("requirements") or [] if isinstance(r, dict)]
    if not chunks and not requirements:
        return issues, proposals
    chunk_tokens = [_tokens(c.get("text", "")) for c in chunks]
    nodes = {n["id"]: n for n in graph.get("nodes", []) or [] if isinstance(n, dict) and n.get("id")}
    root = next((nid for nid, n in nodes.items() if n.get("type") == "System"), None)
    model_requirements = {_norm(n.get("name")) for n in nodes.values() if n.get("type") == "Requirement"}
    for nid, node in nodes.items():
        if node.get("type") != "Requirement":
            continue
        tokens = _tokens(node.get("name")) | _tokens(node.get("description"))
        if tokens and not any(tokens & chunk for chunk in chunk_tokens):
            issues.append({"kind": "ungrounded_requirement", "node": nid,
                           "message": f"requirement {node.get('name')} is not supported by any document"})
    for requirement in requirements:
        rid = str(requirement.get("name") or requirement.get("id") or "")
        key = _norm(rid)
        if not rid or key in model_requirements:
            continue
        model_requirements.add(key)                 # a name counts once, across documents
        issues.append({"kind": "doc_gap", "node": requirement.get("id"),
                       "message": f"documented requirement {rid} is missing from the model"})
        proposals.append({"op": "add_node", "node": {
            "id": requirement.get("id"), "type": "Requirement", "name": rid, "parent": root,
            "description": requirement.get("description"), "evidence": requirement.get("evidence"),
        }})
    return issues, proposals


def review(graph: dict, docs: dict | None = None) -> dict:
    issues: list[dict] = []
    proposals: list[dict] = []
    nodes = {n["id"]: n for n in graph.get("nodes", []) or [] if isinstance(n, dict) and n.get("id")}

    for nid, node in nodes.items():
        if node.get("parent") and node["parent"] not in nodes:
            issues.append({"kind": "dangling_parent", "node": nid})
            proposals.append({"op": "update_node", "id": nid, "patch": {"parent": None}})
        if not node.get("evidence"):
            issues.append({"kind": "missing_evidence", "node": nid})

    for violation in constraints.evaluate(graph):
        issues.append({
            "kind": "constraint", "severity": violation.get("severity", "error"),
            "message": violation.get("message"), "node": violation.get("node"),
        })
        rule = violation.get("constraint") or {}
        edge = violation.get("edge")
        if rule.get("kind") == "forbid_edge" and edge:
            proposals.append({"op": "remove_edge", "source": edge.get("source"),
                              "target": edge.get("target"), "type": edge.get("type")})

    coverage = analysis.coverage(graph)
    for rid in coverage.get("uncovered", []):
        issues.append({"kind": "uncovered_requirement", "node": rid})

    doc_issues, doc_proposals = _doc_issues(graph, docs)
    issues.extend(doc_issues)
    proposals.extend(doc_proposals)

    result = {"issues": issues, "proposals": proposals, "stable": not issues}
    result["diagnostics"] = diagnostics.from_review(result)     # G2/ADR-0031
    return result


def reconcile(graph: dict, apply_fixes: bool = False, docs: dict | None = None) -> dict:
    report = review(graph, docs)
    result = {"divergences": report["issues"], "proposals": report["proposals"],
              "stable": report["stable"], "diagnostics": report.get("diagnostics", [])}
    if apply_fixes and report["proposals"]:
        new_model, _ = edit_mod.apply_operations(graph, report["proposals"], auto_repair=True)
        after = review(new_model, docs)
        result["applied"] = len(report["proposals"])
        result["model"] = new_model
        result["convergence"] = {"before": len(report["issues"]), "after": len(after["issues"])}
        result["stable"] = not after["issues"]
    return result
