"""Hierarchical C4 scoping and aggregation (H1).

C4 is a *hierarchy* — ``System -> Container -> Component -> Module``. Reconstruction
must never hand the whole graph to the agent in one prompt: it works on a **scope**
(a subtree rooted at one node) and the results are **aggregated** level by level.
This module provides the level model, subtree/scope queries, a *bounded* per-scope
summary for prompts, and a roll-up (aggregate) view of a scope.

The functions are pure and deterministic, so they are shared by the runner, the
prompt builders and the projection/renderer.
"""
from __future__ import annotations

import json

# C4 backbone levels. Actors / external systems sit at the top level beside the
# System. Non-backbone elements (Interface/Operation/DataEntity/…) are *content*
# inside a backbone element, so they get a deep level and always roll up to their
# owner (G4) — a level view then shows the components, not every aspect node.
LEVELS = {
    "System": 1,
    "Actor": 1,
    "ExternalSystem": 1,
    "Container": 2,
    "Component": 3,
    "Module": 4,
}
DEFAULT_LEVEL = 9


def level_of(node) -> int:
    """C4 level of a node (System=1 … Module=4; unknown types default to 3)."""
    return LEVELS.get(str((node or {}).get("type")), DEFAULT_LEVEL)


def _index(nodes) -> dict:
    return {n.get("id"): n for n in nodes if n.get("id")}


def children_of(nodes, parent_id) -> list:
    """Direct children of ``parent_id`` (order preserved)."""
    return [n for n in nodes if n.get("parent") == parent_id]


def scope_ids(nodes, root_id) -> set:
    """Every node id in the subtree rooted at ``root_id`` (root included)."""
    by_parent: dict = {}
    for node in nodes:
        by_parent.setdefault(node.get("parent"), []).append(node.get("id"))
    seen: set = set()
    stack = [root_id]
    while stack:
        current = stack.pop()
        if current in seen:
            continue
        seen.add(current)
        stack.extend(by_parent.get(current, []))
    return seen


def ancestor_ids(nodes, node_id) -> list:
    """Ancestor ids of ``node_id``, nearest parent first."""
    index = _index(nodes)
    out: list = []
    current = index.get(node_id)
    while current is not None:
        current = index.get(current.get("parent"))
        if current is None:
            break
        out.append(current.get("id"))
    return out


def scopes_at_level(nodes, level: int) -> list:
    """Nodes whose level equals ``level`` (a candidate scope root per component)."""
    return [n for n in nodes if level_of(n) == int(level)]


def _owner_at(node, level: int, index: dict):
    """The representative of ``node`` at ``level``: itself if shallower/equal,
    otherwise its nearest ancestor at ``level`` (the classic C4 roll-up)."""
    current = node
    while current is not None:
        if level_of(current) <= int(level):
            return current.get("id")
        parent = current.get("parent")
        current = index.get(parent) if parent else None
    return node.get("id")


def aggregation_metrics(graph) -> dict:
    """How the graph collapses per C4 level (H4): visible nodes and aggregated edges.

    For each level it reports how many nodes remain visible (the elements at or
    above the level) and how many edges the model collapses to (with the raw edge
    count), i.e. the "weight" of the drawing at that zoom level.
    """
    nodes = graph.get("nodes") or []
    edges = graph.get("edges") or []
    index = _index(nodes)
    out: dict = {}
    for level in (1, 2, 3, 4):
        owner = {n.get("id"): _owner_at(n, level, index) for n in nodes}
        visible = {o for o in owner.values() if o}
        collapsed: dict = {}
        for edge in edges:
            a, b = owner.get(edge.get("source")), owner.get(edge.get("target"))
            if not a or not b or a == b:
                continue
            key = (a, b, edge.get("type"))
            collapsed[key] = collapsed.get(key, 0) + 1
        out[str(level)] = {
            "nodes": len(visible),
            "edges": len(collapsed),
            "raw_edges": sum(collapsed.values()),
            "collapsed": sum(1 for c in collapsed.values() if c > 1),
        }
    return out


def groups(graph, visible_ids=None) -> list:
    """Nested C4 group boxes (G1): every node whose children are visible is a *group*.

    Returns a flat list of ``{id, label, type, members, parent}`` — one box per parent,
    with the visible child ids as ``members`` and the nearest ancestor group as
    ``parent`` (so boxes nest: System ⊃ Container ⊃ Component). This mirrors the C4
    boundary boxes mermaid draws (``System_Boundary``/``Container_Boundary``) and is
    what turns a flat heap into an organised diagram. ``visible_ids`` restricts the
    members to the current view (a C4 level or a drilled-in scope).
    """
    nodes = graph.get("nodes") or []
    index = _index(nodes)
    want = None if visible_ids is None else {str(i) for i in visible_ids}
    kids: dict = {}
    for node in nodes:
        node_id, parent = node.get("id"), node.get("parent")
        if not node_id or parent is None or parent not in index:
            continue
        if want is not None and node_id not in want:
            continue
        kids.setdefault(parent, []).append(node_id)
    kids = {pid: sorted(ids) for pid, ids in kids.items() if ids}

    def nest_parent(group_id):
        parent = (index.get(group_id) or {}).get("parent")
        while parent is not None:
            if parent in kids:
                return parent
            parent = (index.get(parent) or {}).get("parent")
        return None

    out = []
    for group_id, members in kids.items():
        node = index.get(group_id) or {}
        out.append({"id": group_id, "label": node.get("name") or group_id,
                    "type": node.get("type"), "members": members,
                    "parent": nest_parent(group_id)})
    out.sort(key=lambda g: (str(g.get("parent")), g["id"]))
    return out


def aspect_scopes(nodes, spec: dict, max_scopes: int = 40) -> list:
    """The scope roots to run one aspect pass over (H2).

    An aspect's new elements may anchor to a fixed set of backbone kinds
    (``ANCHORS``). The pass is run once per node of the *deepest* such kind, so a
    pass only ever sees a small, bounded scope instead of the whole graph.
    """
    from .metamodel import ANCHORS

    anchor_kinds: set = set()
    for node_type in spec.get("node_types") or ():
        anchor_kinds |= set(ANCHORS.get(node_type) or ())
    candidates = [n for n in nodes if n.get("type") in anchor_kinds]
    if not candidates:
        return []
    deepest = max(level_of(n) for n in candidates)
    candidates = [n for n in candidates if level_of(n) == deepest]
    return candidates[: max(1, int(max_scopes))]


def _brief(node) -> dict:
    return {"id": node.get("id"), "type": node.get("type"),
            "name": node.get("name"), "parent": node.get("parent")}


def scope_summary(graph, root_id, max_children: int = 40, max_chars: int = 40000,
                  keep_types=None) -> str:
    """Bounded, deterministic ``{nodes, edges}`` view of one scope (prompt-ready).

    Carries only what a scoped agent needs to anchor new elements: the scope root,
    its ancestor chain (so new nodes may attach to a Container/System too), its
    **direct** children (capped) and the edges among these nodes. The whole graph is
    never serialized, so the prompt stays within budget for any graph size.

    ``keep_types`` restricts the children to a node-type set — the aspect pass uses
    it exactly like ``graph_summary`` (its own types + the kinds it may anchor to),
    so one aspect is never flooded with another aspect's elements.
    """
    nodes = graph.get("nodes") or []
    index = _index(nodes)
    root = index.get(root_id)
    if root is None:
        return json.dumps({"scope": root_id, "nodes": [], "edges": [], "child_count": 0},
                          ensure_ascii=False, sort_keys=True)

    ancestors = [index[a] for a in ancestor_ids(nodes, root_id) if a in index]
    kids_all = children_of(nodes, root_id)
    if keep_types is not None:
        kids_all = [k for k in kids_all if k.get("type") in keep_types]
    total_children = len(kids_all)

    def render(kids: list) -> str:
        keep = [root] + ancestors + kids
        ids = {n.get("id") for n in keep}
        edges = [e for e in (graph.get("edges") or [])
                 if e.get("source") in ids and e.get("target") in ids]
        return json.dumps({
            "scope": root_id,
            "nodes": [_brief(n) for n in keep],
            "edges": [{"source": e.get("source"), "target": e.get("target"), "type": e.get("type")}
                      for e in edges],
            "child_count": total_children,
        }, ensure_ascii=False, sort_keys=True)

    kids = kids_all[: max(0, int(max_children))]
    text = render(kids)
    while len(text) > int(max_chars) and kids:
        kids = kids[: max(0, len(kids) // 2)]
        text = render(kids)
    return text


def aggregate(graph, root_id) -> dict:
    """Roll a scope up for its parent level: children counts and aggregated edges.

    Edges are aggregated by type; an edge whose endpoints lie in different direct
    children of the scope becomes one boundary edge between those children, with a
    count — i.e. C4-style aggregation of the level below.
    """
    nodes = graph.get("nodes") or []
    index = _index(nodes)
    root = index.get(root_id)
    if root is None:
        return {"root": None, "children": [], "edge_counts": {}, "boundary_edges": []}

    def owner(child_id):
        """The direct child of ``root_id`` that contains ``child_id`` (or None)."""
        if child_id == root_id:
            return None
        current = child_id
        parent = index.get(current, {}).get("parent") if current in index else None
        while parent is not None and parent != root_id:
            current, parent = parent, index.get(parent, {}).get("parent")
        return current if parent == root_id else None

    inside = scope_ids(nodes, root_id)
    kids = children_of(nodes, root_id)
    edge_counts: dict = {}
    boundary: dict = {}
    for edge in graph.get("edges") or []:
        src, tgt, etype = edge.get("source"), edge.get("target"), edge.get("type")
        if src not in inside and tgt not in inside:
            continue
        edge_counts[etype] = edge_counts.get(etype, 0) + 1
        owner_src, owner_tgt = owner(src), owner(tgt)
        if owner_src is None or owner_tgt is None or owner_src == owner_tgt:
            continue
        key = (owner_src, owner_tgt, etype)
        boundary[key] = boundary.get(key, 0) + 1
    return {
        "root": _brief(root),
        "children": [_brief(k) for k in kids],
        "child_count": len(kids),
        "edge_counts": dict(sorted(edge_counts.items())),
        "boundary_edges": [
            {"source": s, "target": t, "type": ty, "count": c}
            for (s, t, ty), c in sorted(boundary.items())
        ],
    }
