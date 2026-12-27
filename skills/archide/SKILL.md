---
name: archide
description: Use ArchIDE to reconstruct, query and validate an architecture graph (C4 + aspects) from a repository or a description. Ships read-only MCP tools (archide.*) and an HTTP API; the graph is the source of truth, diagrams are projections.
---

# ArchIDE skill

ArchIDE is a workspace where the **architecture graph is the source of truth** (metamodel + evidence)
and diagrams are **projections** of it. Use this skill when you need a source-backed architecture of a
repository, or to validate/review/compare architecture models.

## When to use

- You need a **source-backed architecture graph / C4 diagram** of a repository.
- You need to **validate** or **review** a model, check **coverage**, or compute a **delta** between versions.
- You want to answer "which diagram/aspect fits this question?".

## How

### MCP (preferred)

Start the stdio server, then call its tools:

```bash
PYTHONPATH=archide-poc python3 archide-poc/mcp_server.py
```

Tools: `archide.list_models`, `archide.get_model`, `archide.validate`, `archide.review`,
`archide.coverage`, `archide.guide`, `archide.delta`.

### HTTP API

- `POST /api/reconstruct {repo, agent}` — reconstruct a graph (needs an LLM/runner).
- `GET /api/models/<name>` — the graph JSON (the source of truth).
- `POST /api/models/<name>/validate` · `/review` · `/coverage` — checks.
- `POST /api/guide {q}` — recommend an aspect/diagram for a question.
- `POST /api/delta {before, after}` — temporal delta (Before → Delta → After) with a receipt.

## Examples

- "Map this repository's architecture" → reconstruct, then `archide.get_model` to read the graph.
- "What data is stored?" → `archide.guide {q: "what data is stored"}` → open the `data` aspect.
- "Is the model valid?" → `archide.validate {name: "checkout"}`.
- "What changed between v1 and v2?" → `archide.delta {before: "v1", after: "v2"}`.

## Notes

- Tools are **read-only** analysis (no code execution, no repository writes).
- **Reconstruction** needs an external LLM/runner; the deterministic test profile uses `mode=mock`.
- The graph is authoritative; never treat a rendered diagram as the source of truth.
