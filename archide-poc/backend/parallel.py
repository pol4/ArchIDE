"""Opt-in parallel aspect reconstruction (R11/A4++).

Runs independent per-aspect subagents concurrently, then merges their candidates
**serially in a fixed order** through the edit gate (`enforce_aspect` +
`validate_graph` + rollback). The LLM work happens in the subagents; the merge is
deterministic and safe, so a slow/failed aspect cannot corrupt the graph.

`run_one(aspect) -> candidate_graph` and `merge(graph, aspect, candidate) ->
(graph, report)` are injected: the caller wires them to a real agent session or a
scripted one (tests), and the engine stays free of I/O.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor


def run_aspects_parallel(graph: dict, aspects: list, run_one, merge,
                         max_workers: int = 4, on_event=None) -> tuple[dict, dict]:
    """Reconstruct ``aspects`` concurrently, merge serially in ``aspects`` order."""
    emit = on_event or (lambda *_a: None)
    order = list(aspects)
    outcomes: dict = {}
    workers = max(1, min(int(max_workers or 4), max(1, len(order))))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(run_one, aspect): aspect for aspect in order}
        for future in futures:
            aspect = futures[future]
            try:
                outcomes[aspect] = future.result()
            except Exception as exc:  # noqa: BLE001 - one failing subagent must not fail the run
                outcomes[aspect] = exc

    merged = graph
    reports: dict = {}
    for aspect in order:                      # serial, deterministic merge order
        candidate = outcomes.get(aspect)
        if isinstance(candidate, Exception):
            emit("error", f"aspect `{aspect}` subagent failed: {candidate}")
            continue
        if not candidate:
            continue
        merged, report = merge(merged, aspect, candidate)
        reports[aspect] = report
    return merged, reports
