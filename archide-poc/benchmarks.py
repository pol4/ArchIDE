"""G5/ADR-0044: reconstruction benchmarks (offline, stdlib).

Given case dirs — each with ``reference.json`` (the target architecture), ``result.json``
(a reconstructed/delivered graph) and an optional ``meta.json`` (``{"tokens": N,
"seconds": X}``) — compute per-case **node coverage** (vs the reference) and **edge
fidelity** (precision/recall/F1), plus the recorded time/tokens. Deterministic; the CLI
prints a summary and writes a JSON report. Benchmarks never gate (exit 0).

Usage::

    python3 archide-poc/benchmarks.py --cases benchmarks/cases --json benchmarks/report.json
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from backend import graphdiff  # noqa: E402


def _load(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def _basename(value) -> str:
    return re.sub(r"[^a-z0-9.]+", "", str(value or "").split("/")[-1].lower())


def _edge_key(edge: dict):
    return (_basename(edge.get("source")), str(edge.get("type") or ""), _basename(edge.get("target")))


def _fidelity(reference: dict, result: dict) -> dict:
    ref = {_edge_key(e) for e in (reference.get("edges") or [])}
    res = {_edge_key(e) for e in (result.get("edges") or [])}
    tp = len(ref & res)
    recall = tp / len(ref) if ref else 1.0
    precision = tp / len(res) if res else 1.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    return {"ref_edges": len(ref), "res_edges": len(res), "tp": tp,
            "recall": round(recall, 3), "precision": round(precision, 3), "f1": round(f1, 3)}


def case_metrics(reference: dict, result: dict, meta: dict | None = None) -> dict:
    diff = graphdiff.diff(reference, result)
    metrics = {
        "node_coverage": diff["summary"]["coverage"],
        "nodes_reference": diff["summary"]["target_elements"],
        "nodes_result": diff["summary"]["result_elements"],
    }
    metrics.update(_fidelity(reference, result))
    meta = meta or {}
    metrics["tokens"] = meta.get("tokens")
    metrics["seconds"] = meta.get("seconds")
    return metrics


def run(cases_dir: str) -> list[dict]:
    cases: list[dict] = []
    for name in sorted(os.listdir(cases_dir)):
        case_dir = os.path.join(cases_dir, name)
        reference = os.path.join(case_dir, "reference.json")
        result = os.path.join(case_dir, "result.json")
        if not (os.path.isfile(reference) and os.path.isfile(result)):
            continue
        meta = None
        meta_path = os.path.join(case_dir, "meta.json")
        if os.path.isfile(meta_path):
            try:
                meta = _load(meta_path)
            except (OSError, json.JSONDecodeError):
                meta = None
        metrics = case_metrics(_load(reference), _load(result), meta)
        metrics["case"] = name
        cases.append(metrics)
    return cases


def _numbers(cases: list[dict], key: str) -> list:
    return [c[key] for c in cases if isinstance(c.get(key), (int, float))]


def aggregate(cases: list[dict]) -> dict:
    def mean(key):
        vals = _numbers(cases, key)
        return round(sum(vals) / len(vals), 3) if vals else None

    def total(key):
        vals = _numbers(cases, key)
        return round(sum(vals), 3) if vals else None

    return {"cases": len(cases), "mean_node_coverage": mean("node_coverage"), "mean_f1": mean("f1"),
            "mean_recall": mean("recall"), "mean_precision": mean("precision"),
            "total_tokens": total("tokens"), "total_seconds": total("seconds")}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="ArchIDE reconstruction benchmarks")
    parser.add_argument("--cases", required=True, help="directory of case dirs")
    parser.add_argument("--json", dest="out", default=None, help="write the full report here")
    args = parser.parse_args(argv)

    cases = run(args.cases)
    result = {"cases": cases, "aggregate": aggregate(cases)}
    for case in cases:
        print(f'{case["case"]}: coverage={case["node_coverage"]} f1={case["f1"]} '
              f'tokens={case.get("tokens")} seconds={case.get("seconds")}')
    print("aggregate:", json.dumps(result["aggregate"], ensure_ascii=False))
    if args.out:
        with open(args.out, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
