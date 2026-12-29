"""R39: consolidate near-duplicate nodes to cut reconstruction noise.

A strong model often re-emits the same logical element with a new id (e.g. one
`Operation` per function under the same `Interface`). Two nodes are considered the same
when they share `type` + normalised `name` + `parent` — then they are merged: the surplus
ids are dropped and every edge is re-pointed to the kept id (self/duplicate edges dropped).
Deterministic and lossless for distinct elements (a different parent or name is preserved).
"""
from __future__ import annotations

import re


def _norm(value) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(value or "").lower())


def dedupe(graph: dict) -> tuple[dict, dict]:
    """Merge nodes that are the same element; returns ``(graph, report)``."""
    nodes = []
    remap: dict[str, str] = {}
    seen_key: dict[tuple, str] = {}
    for node in graph.get("nodes") or []:
        nid = node.get("id")
        if not nid:
            continue
        key = (node.get("type"), _norm(node.get("name") or nid), node.get("parent"))
        kept = seen_key.get(key)
        if kept is not None:
            remap[str(nid)] = kept
            continue
        seen_key[key] = nid
        nodes.append(node)

    if not remap:
        return {"nodes": nodes, "edges": list(graph.get("edges") or [])}, {"merged": 0, "dropped_edges": 0}

    def repoint(value):
        return remap.get(value, value)

    # a merged node may have been a `parent`: re-point children too, or they dangle.
    out_nodes = []
    for node in nodes:
        parent = node.get("parent")
        out_nodes.append({**node, "parent": repoint(parent)} if parent in remap else node)

    edges = []
    seen: set[tuple] = set()
    dropped = 0
    for edge in graph.get("edges") or []:
        source = repoint(edge.get("source"))
        target = repoint(edge.get("target"))
        if source == target:
            dropped += 1
            continue
        key = (source, target, edge.get("type"))
        if key in seen:
            dropped += 1
            continue
        seen.add(key)
        edges.append({**edge, "source": source, "target": target})
    return {"nodes": out_nodes, "edges": edges}, {"merged": len(remap), "dropped_edges": dropped}
