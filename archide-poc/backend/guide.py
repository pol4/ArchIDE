"""G3/ADR-0038: suggest an aspect (and diagram type) for a free-text question.

Deterministic keyword/synonym scoring over the 10 canonical aspects (see
``backend/metamodel.ASPECTS``). No LLM: the same text always yields the same answer,
so it is safe to test and cheap to run.
"""
from __future__ import annotations

# aspect -> the diagram type that best presents it (mirrors the viewer's view types)
ASPECT_DIAGRAM = {
    "structure": "c4",
    "interface": "sequence",
    "data": "erd",
    "behavior": "state",
    "process": "bpmn",
    "access": "table",
    "deployment": "deployment",
    "quality": "table",
    "aggregation": "graph",
    "crosscutting": "trace",
}

_KEYWORDS = {
    "structure": ["system", "container", "component", "module", "service", "monolith",
                  "layer", "dependency", "subsystem", "decomposition", "structure"],
    "interface": ["api", "interface", "operation", "endpoint", "call", "request", "response",
                  "message", "protocol", "rest", "grpc", "contract", "sequence"],
    "data": ["data", "database", "store", "schema", "entity", "table", "attribute",
             "column", "persist", "storage", "erd"],
    "behavior": ["state", "transition", "lifecycle", "retry", "event", "machine",
                 "behaviour", "behavior", "status"],
    "process": ["process", "workflow", "activity", "task", "bpmn", "flow", "gateway",
                "pipeline", "approval", "step"],
    "access": ["role", "permission", "policy", "principal", "auth", "authorization",
               "authentication", "access", "rbac"],
    "deployment": ["deploy", "deployment", "node", "environment", "runtime", "infra",
                   "kubernetes", "k8s", "cluster", "host", "topology"],
    "quality": ["nfr", "slo", "sla", "latency", "performance", "constraint", "reliability"],
    "aggregation": ["aggregation", "aggregate", "facade"],
    "crosscutting": ["capability", "decision", "requirement", "artifact", "traceability",
                     "trace", "agent", "adr"],
}


def suggest(text: str) -> dict:
    """Recommend an aspect for ``text`` (deterministic)."""
    query = (text or "").lower()
    scores: dict[str, int] = {}
    matched: dict[str, list[str]] = {}
    for aspect, words in _KEYWORDS.items():
        hits = [w for w in words if w in query]
        score = sum(2 if " " in w else 1 for w in hits)
        if aspect in query or aspect.replace("_", " ") in query:
            score += 3                                   # naming the aspect is the strongest signal
        if score:
            scores[aspect] = score
            matched[aspect] = hits
    if not scores:
        return {"aspect": "structure", "diagram": "c4", "score": 0, "keywords": [],
                "reason": "no clear signal — defaulting to the structural (C4) view",
                "candidates": []}
    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    top = ranked[0][0]
    return {
        "aspect": top,
        "diagram": ASPECT_DIAGRAM.get(top, "graph"),
        "score": scores[top],
        "keywords": matched[top],
        "reason": "matched: " + ", ".join(matched[top]) if matched[top] else f"aspect `{top}`",
        "candidates": [{"aspect": a, "score": s} for a, s in ranked[1:4]],
    }
