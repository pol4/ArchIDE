"""End-to-end acceptance of a delivered result against the target model (Ф5/Ф8.3, D12).

The architect keeps the **target** model; an external code-generation agent delivers a
repository that is reconstructed into a **result** graph. Acceptance consolidates the
three signals into one verdict so "цель ↔ результат" is checked in one place, in prod:

* **graph diff** (`graphdiff`) — matched / missing / extra / changed + requirement coverage;
* **trace-marker conformance** (`generate.conformance`) — signed markers verified, unknown
  elements rejected;
* **coverage matrix** (`generate.coverage_matrix`) — how much of the target carries an
  artifact (`implemented_by` / `tested_by` / `deployed_as`).

A verdict is ``ok`` only when the diff has no blocking gap and conformance passes.
"""
from __future__ import annotations

from . import diagnostics, generate, graphdiff


def accept(cfg: dict, target: dict, result: dict, scope: str | None = None, markers=None) -> dict:
    diff = graphdiff.diff(target, result, scope)
    conformance = generate.conformance(cfg, target, markers or [])
    coverage = generate.coverage_matrix(target)
    summary = diff.get("summary") or {}
    ok = diff.get("verdict") == "ok" and conformance.get("ok") is True
    return {
        "verdict": "ok" if ok else "gaps",
        "scope": diff.get("scope"),
        "diff": diff,
        "conformance": conformance,
        "diagnostics": diagnostics.federate(diff=diff),     # G2/ADR-0031
        "coverage": {
            "covered": coverage.get("covered"),
            "total": coverage.get("total"),
            "ratio": coverage.get("ratio"),
            "uncovered": conformance.get("uncovered"),
        },
        "summary": {
            "target_elements": summary.get("target_elements"),
            "result_elements": summary.get("result_elements"),
            "matched": summary.get("matched"),
            "missing": summary.get("missing"),
            "extra": summary.get("extra"),
            "coverage": summary.get("coverage"),
            "requirements_uncovered": len((diff.get("requirements") or {}).get("uncovered") or []),
        },
    }
