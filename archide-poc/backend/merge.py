"""Merge two reconstructed graphs (from source code and from documentation).

Elements present in both graphs get ``sources: ["code","docs"]``; single-source
elements are **deviations** and carry a human-readable ``note``. The result is a
single annotated graph that the UI can filter by source.
"""
from __future__ import annotations

import re


def _norm(value) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(value or "").lower())


def _key(node: dict, root) -> str:
    if root is not None and node is root:
        return "__root__"
    return f"{node.get('type', '?')}::{_norm(node.get('name') or node.get('id'))}"


def _deviation_note(sources: list[str]) -> str:
    if sources == ["code"]:
        return "only in source code (not documented)"
    if sources == ["docs"]:
        return "only in documentation (not in code)"
    return ""


def merge_graphs(code: dict, docs: dict) -> dict:
    cn = [n for n in (code.get("nodes") or []) if n.get("id")]
    dn = [n for n in (docs.get("nodes") or []) if n.get("id")]
    croot = next((n for n in cn if not n.get("parent")), None)
    droot = next((n for n in dn if not n.get("parent")), None)

    merged: dict[str, dict] = {}
    src_key: dict[tuple[str, str], str] = {}
    by_id: dict[str, str] = {}          # node id -> merged key

    def add_nodes(source: str, nodes: list[dict], root) -> None:
        for node in nodes:
            nid = node.get("id")
            # ids are stable URIs: two merged entries must never share one, or the
            # whole graph fails validation ("duplicate node id"). A documented
            # element that carries the same id but a slightly different name used
            # to land under a second key — match on the id first.
            if nid and nid in by_id:
                key = by_id[nid]
            else:
                base = _key(node, root)
                key = base
                if key in merged and source in merged[key]["sources"]:
                    i = 2
                    while f"{base}#{i}" in merged:
                        i += 1
                    key = f"{base}#{i}"
            src_key[(source, nid)] = key
            if key not in merged:
                item = dict(node)
                item["sources"] = [source]
                merged[key] = item
                if nid:
                    by_id[nid] = key
            else:
                item = merged[key]
                if source not in item["sources"]:
                    item["sources"].append(source)
                    item["sources"].sort()
                item["evidence"] = list(dict.fromkeys((item.get("evidence") or []) + (node.get("evidence") or [])))
                if not item.get("description"):
                    item["description"] = node.get("description")
                if _norm(item.get("parent")) and _norm(node.get("parent")) and _norm(item["parent"]) != _norm(node["parent"]):
                    item["note"] = "containment differs between code and documentation"

    add_nodes("code", cn, croot)
    add_nodes("docs", dn, droot)

    id_of = {key: item["id"] for key, item in merged.items()}

    for item in merged.values():
        source = item["sources"][0]
        parent = item.get("parent")
        if parent:
            mapped = src_key.get((source, parent))
            if mapped:
                item["parent"] = id_of.get(mapped, parent)

    merged_edges: dict[str, dict] = {}
    for source, graph in (("code", code), ("docs", docs)):
        for edge in (graph.get("edges") or []):
            sk = src_key.get((source, edge.get("source")))
            tk = src_key.get((source, edge.get("target")))
            if not sk or not tk:
                continue
            ekey = f"{edge.get('type', '?')}::{sk}->{tk}"
            if ekey not in merged_edges:
                merged_edges[ekey] = {
                    "source": edge.get("source"),
                    "target": edge.get("target"),
                    "type": edge.get("type"),
                    "description": edge.get("description"),
                    "evidence": list(edge.get("evidence") or []),
                    "sources": [source],
                }
            else:
                item = merged_edges[ekey]
                if source not in item["sources"]:
                    item["sources"].append(source)
                    item["sources"].sort()
                item["evidence"] = list(dict.fromkeys(item["evidence"] + list(edge.get("evidence") or [])))

    for edge in merged_edges.values():
        source = edge["sources"][0]
        edge["source"] = id_of.get(src_key.get((source, edge["source"])), edge["source"])
        edge["target"] = id_of.get(src_key.get((source, edge["target"])), edge["target"])

    for item in merged.values():
        item["deviation"] = len(item["sources"]) < 2
        if item["deviation"]:
            item.setdefault("note", _deviation_note(item["sources"]))
    for edge in merged_edges.values():
        edge["deviation"] = len(edge["sources"]) < 2
        if edge["deviation"]:
            edge.setdefault("note", _deviation_note(edge["sources"]))

    nodes_out: list[dict] = []
    seen_ids: set[str] = set()
    for item in merged.values():
        nid = item.get("id")
        if nid and nid in seen_ids:
            continue                    # never emit the same id twice
        if nid:
            seen_ids.add(nid)
        nodes_out.append(item)

    return {"nodes": nodes_out, "edges": list(merged_edges.values())}


def candidates(code: dict, docs: dict) -> dict:
    """Identity-resolution candidates between two graphs (Ф3.3)."""
    def keys(graph):
        out: dict[str, list[str]] = {}
        for node in graph.get("nodes", []) or []:
            if not isinstance(node, dict):
                continue
            key = f"{node.get('type', '?')}::{_norm(node.get('name') or node.get('id'))}"
            out.setdefault(key, []).append(node.get("id"))
        return out

    ck, dk = keys(code), keys(docs)
    auto_matched: list[dict] = []
    ambiguous: list[dict] = []
    for key, cids in ck.items():
        dids = dk.get(key)
        if not dids:
            continue
        if len(cids) == 1 and len(dids) == 1:
            auto_matched.append({"code": cids[0], "docs": dids[0]})
        else:
            ambiguous.append({"key": key, "code": cids, "docs": dids})
    code_only = [cid for key, ids in ck.items() if key not in dk for cid in ids]
    docs_only = [did for key, ids in dk.items() if key not in ck for did in ids]
    return {"auto_matched": auto_matched, "ambiguous": ambiguous, "code_only": code_only, "docs_only": docs_only}

# ---------------------------------------------------------------------------
# Покрытие: все ли уровни C4 и все ли аспекты представлены в графе
# ---------------------------------------------------------------------------
C4_LEVELS = [("L1", "System"), ("L2", "Container"), ("L3", "Component"), ("L4", "Module")]


def coverage_report(graph: dict) -> dict:
    """Сколько элементов на каждом уровне C4 и в каждом аспекте, и что пусто.

    Нужно, чтобы неполнота модели была видна сразу: «все аспекты» и «все уровни»
    — проверяемое утверждение, а не впечатление от картинки.
    """
    from . import metamodel as metamodel_mod

    nodes = [n for n in (graph.get("nodes") or []) if n]
    by_id = {n["id"]: n for n in nodes}

    def depth(node: dict) -> int:
        seen, current, k = set(), node, 0
        while current and current.get("parent") in by_id and k < 12:
            if current["id"] in seen:
                break
            seen.add(current["id"])
            current = by_id[current["parent"]]
            k += 1
        return k

    levels: dict[str, int] = {name: 0 for name, _ in C4_LEVELS}
    for node in nodes:
        for name, type_name in C4_LEVELS:
            if node.get("type") == type_name:
                levels[name] += 1
                break

    aspects: dict[str, int] = {}
    for node in nodes:
        aspect = metamodel_mod.aspect_of(node.get("type"))
        aspects[aspect] = aspects.get(aspect, 0) + 1

    # Иерархия: каждый контейнер/система с числом детей по типам — по ней удобно
    # сверять модель с документацией («плоскость и её сервисы»).
    children: dict[str, list[dict]] = {}
    for node in nodes:
        parent = node.get("parent")
        if parent and parent in {n["id"] for n in nodes}:
            children.setdefault(parent, []).append(node)
    hierarchy = []
    for node in nodes:
        if node.get("type") not in ("System", "Container", "Environment", "Node"):
            continue
        kids = children.get(node["id"]) or []
        if not kids and node.get("type") != "System":
            continue
        by_type: dict[str, int] = {}
        for kid in kids:
            by_type[str(kid.get("type"))] = by_type.get(str(kid.get("type")), 0) + 1
        hierarchy.append({"id": node["id"], "name": node.get("name") or node["id"],
                          "type": node.get("type"), "children": len(kids), "by_type": by_type})
    hierarchy.sort(key=lambda item: -item["children"])

    all_aspects = list(metamodel_mod.ASPECTS.keys())
    # H4: how the flat model collapses per C4 level (visible nodes / aggregated edges)
    try:
        from . import scope as scope_mod
        aggregation = scope_mod.aggregation_metrics(graph)
    except Exception:  # noqa: BLE001 - metrics must never break the report
        aggregation = {}
    return {
        "nodes": len(nodes),
        "levels": levels,
        "aspects": aspects,
        "hierarchy": hierarchy,
        "aggregation": aggregation,
        "missing_levels": [name for name, count in levels.items() if not count],
        "missing_aspects": [a for a in all_aspects if not aspects.get(a)],
    }


def next_steps(graph: dict) -> list[str]:
    """Deterministic coverage-driven plan (R11/A3): what to reconstruct next.

    The host can hand these steps to the agent (or the UI can show them) instead of
    a blind repair loop: the plan is derived from the actual coverage gaps.
    """
    cov = coverage_report(graph)
    steps = [f"reconstruct aspect `{a}`" for a in cov.get("missing_aspects", [])]
    steps += [f"add C4 level `{name}`" for name in cov.get("missing_levels", [])]
    return steps


def coverage_targets(graph: dict, attempted=None, limit: int = 0) -> list[str]:
    """Aspects still missing and not yet attempted — the coverage-loop targets (R11/A3.3)."""
    cov = coverage_report(graph)
    done = set(attempted or [])
    targets = [a for a in cov.get("missing_aspects", []) if a not in done]
    if limit and limit > 0:
        targets = targets[:limit]
    return targets
