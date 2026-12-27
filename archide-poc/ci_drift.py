"""G4/ADR-0042: CI drift guard — compare a target model with a delivered model.

Stdlib only; no network, no LLM. Accepts raw graph JSON or a ``{"model": {...}}`` /
``{"graph": {...}}`` wrapper. With ``--fail-on-drift`` it exits non-zero when the
delivered model drifts from the target (missing in-scope elements, changed elements,
or uncovered requirements).

Usage::

    python3 archide-poc/ci_drift.py --target target.json --result result.json \
        --fail-on-drift --json archide-drift.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from backend import graphdiff  # noqa: E402


def _load(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if isinstance(data, dict) and isinstance(data.get("graph"), dict):
        return data["graph"]
    if isinstance(data, dict) and isinstance(data.get("model"), dict):
        return data["model"]
    return data


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="ArchIDE drift guard (target vs delivered)")
    parser.add_argument("--target", required=True, help="target architecture model JSON")
    parser.add_argument("--result", required=True, help="delivered/reconstructed model JSON")
    parser.add_argument("--scope", default=None, help="limit the verdict to a subtree")
    parser.add_argument("--fail-on-drift", action="store_true", help="exit 1 on drift")
    parser.add_argument("--json", dest="out", default=None, help="write the delta report here")
    args = parser.parse_args(argv)

    diff = graphdiff.diff(_load(args.target), _load(args.result), scope=args.scope)
    summary = diff["summary"]
    requirements = diff.get("requirements", {})
    missing_in_scope = [m for m in diff.get("missing", []) if m.get("in_scope")]
    drift = bool(summary.get("missing_in_scope") or summary.get("changed")
                 or requirements.get("uncovered"))
    payload = {"verdict": diff.get("verdict"), "drift": drift, "summary": summary,
               "requirements": requirements, "changed": diff.get("changed", []),
               "missing_in_scope": missing_in_scope}

    if args.out:
        with open(args.out, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"verdict": payload["verdict"], "drift": drift, "summary": summary},
                     ensure_ascii=False))
    return 1 if (drift and args.fail_on_drift) else 0


if __name__ == "__main__":
    sys.exit(main())
