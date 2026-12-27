"""G4/ADR-0040: a minimal MCP (Model Context Protocol) server over stdio.

Speaks JSON-RPC 2.0 (newline-delimited) and exposes **read/analysis** tools over the
saved architecture models, so any MCP-capable agent can interrogate ArchIDE. Stdlib only,
no network. Tools are read-only analysis — no code execution, no repository writes.
"""
from __future__ import annotations

import json
import sys

from backend import analysis as analysis_mod
from backend import config as config_mod
from backend import graphdiff
from backend import guide as guide_mod
from backend import model_store
from backend import review as review_mod
from backend.graph_schema import validate_graph

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "archide", "version": "1.0.0"}


def _models_dir():
    return config_mod.MODELS_DIR


def _load(name: str) -> dict:
    model = model_store.load_model(_models_dir(), str(name))
    if model is None:
        raise ValueError(f"unknown model `{name}`")
    return model


def _list_models(args: dict) -> dict:
    return {"models": model_store.list_models(_models_dir())}


def _get_model(args: dict) -> dict:
    return _load(args.get("name") or "")


def _validate(args: dict) -> dict:
    return validate_graph(_load(args.get("name") or ""))


def _review(args: dict) -> dict:
    return review_mod.review(_load(args.get("name") or ""))


def _coverage(args: dict) -> dict:
    return analysis_mod.coverage(_load(args.get("name") or ""))


def _guide(args: dict) -> dict:
    return guide_mod.suggest(str(args.get("q") or args.get("question") or ""))


def _delta(args: dict) -> dict:
    before = args.get("before")
    after = args.get("after")
    if isinstance(before, str):
        before = _load(before)
    if isinstance(after, str):
        after = _load(after)
    if not isinstance(before, dict) or not isinstance(after, dict):
        raise ValueError("`before`/`after` must be model names or graph objects")
    return graphdiff.delta(before, after)


_TOOLS = [
    ("archide.list_models", "List the saved architecture models.", {}, _list_models),
    ("archide.get_model", "Return a saved architecture model (graph JSON).",
     {"name": {"type": "string"}}, _get_model),
    ("archide.validate", "Validate a model; returns errors and warnings.",
     {"name": {"type": "string"}}, _validate),
    ("archide.review", "Review a model; returns divergences and fix proposals.",
     {"name": {"type": "string"}}, _review),
    ("archide.coverage", "Aspect/requirement coverage of a model.",
     {"name": {"type": "string"}}, _coverage),
    ("archide.guide", "Recommend an aspect/diagram for a question.",
     {"q": {"type": "string"}}, _guide),
    ("archide.delta", "Temporal delta between two models (names or graphs).",
     {"before": {}, "after": {}}, _delta),
]
_TOOL_INDEX = {name: (desc, schema, fn) for name, desc, schema, fn in _TOOLS}


def _tools_list() -> list[dict]:
    return [{"name": name, "description": desc,
             "inputSchema": {"type": "object", "properties": schema}}
            for name, desc, schema, _fn in _TOOLS]


def _text(payload) -> list[dict]:
    return [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}]


def handle(request: dict):
    """Handle one JSON-RPC request; return a response dict (``None`` for notifications)."""
    if not isinstance(request, dict):
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "invalid request"}}
    method = request.get("method")
    req_id = request.get("id")

    if method == "initialize":
        return {"jsonrpc": "2.0", "id": req_id, "result": {
            "protocolVersion": PROTOCOL_VERSION, "capabilities": {"tools": {}}, "serverInfo": SERVER_INFO}}
    if method in ("notifications/initialized", "notifications/cancelled"):
        return None
    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": _tools_list()}}
    if method == "tools/call":
        params = request.get("params") or {}
        name = str(params.get("name") or "")
        entry = _TOOL_INDEX.get(name)
        if entry is None:
            return {"jsonrpc": "2.0", "id": req_id, "result": {
                "content": _text({"error": f"unknown tool `{name}`"}), "isError": True}}
        _desc, _schema, fn = entry
        try:
            result = fn(params.get("arguments") or {})
        except Exception as exc:  # noqa: BLE001 - surface any tool failure as an MCP error result
            return {"jsonrpc": "2.0", "id": req_id, "result": {
                "content": _text({"error": str(exc)}), "isError": True}}
        return {"jsonrpc": "2.0", "id": req_id, "result": {"content": _text(result)}}
    if req_id is None:
        return None
    return {"jsonrpc": "2.0", "id": req_id,
            "error": {"code": -32601, "message": f"method not found: {method}"}}


def main() -> None:  # pragma: no cover - the stdio loop is exercised by running the server
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except json.JSONDecodeError:
            sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": None,
                                         "error": {"code": -32700, "message": "parse error"}}) + "\n")
            sys.stdout.flush()
            continue
        response = handle(request)
        if response is not None:
            sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":  # pragma: no cover
    main()
