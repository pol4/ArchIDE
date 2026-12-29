"""Core reconstruction logic.

Shared by the local runner (in-process) and the sandbox agents (in-container).
It receives already-collected source files, builds the prompt messages, calls an
OpenAI-compatible LLM and returns the graph. No filesystem mounting is involved.

Robustness: LLM output is parsed defensively (fenced / wrapped / nested JSON),
the graph shape is validated, and one repair request is attempted before failing
with a snippet of the offending response.
"""
from __future__ import annotations

import json
import os
import re
import time

FileList = list[tuple[str, str]]

REPAIR_INSTRUCTION = (
    "Your previous answer was not a valid ArchIDE graph. Reply with ONLY a JSON "
    'object of the form {"nodes": [ ... ], "edges": [ ... ]} where `nodes` is a '
    "non-empty array. Every node needs `id` and `type`; every edge needs `source`, "
    "`target` and `type`. No prose, no markdown fences."
)


def build_repo_map(files: FileList) -> str:
    """R11/A7: a compact file→symbols map, so the agent retrieves on demand."""
    lines = []
    for name, content in sorted(files):
        ext = os.path.splitext(name)[1].lower().lstrip(".")
        syms = _symbols(content, ext)[:8]
        suffix = f"  [{', '.join(syms)}]" if syms else f"  ({len(content.splitlines())} lines)"
        lines.append(f"- {name}{suffix}")
    return "\n".join(lines)


def build_messages(prompt: str, files: FileList, retrieval: bool = False) -> list[dict]:
    if retrieval:
        user = (
            f"{prompt}\n\n"
            f"## Repository map ({len(files)} files; symbols per file)\n{build_repo_map(files)}\n\n"
            "## How to work\n"
            "The full source is NOT provided. Inspect it with the tools:\n"
            "- `repo_map`, `list`, `read` (a file, up to 100 lines), `search`, `symbol_def`/`symbol_ref`, `deps`.\n"
            "Reply with ONLY the graph JSON {\"nodes\": [...], \"edges\": [...]} when ready.\n"
        )
        return [{"role": "user", "content": user}]
    tree = "\n".join(f"- {name}" for name, _ in files)
    body = "\n\n".join(f"### FILE: {name}\n```\n{content}\n```" for name, content in files)
    user = (
        f"{prompt}\n\n"
        f"## Repository file tree ({len(files)} files)\n{tree}\n\n"
        f"## File contents\n{body}"
    )
    return [{"role": "user", "content": user}]


def _find_graph(obj) -> dict | None:
    """Locate a {nodes, edges} object anywhere in the parsed JSON."""
    if isinstance(obj, dict):
        if isinstance(obj.get("nodes"), list):
            return {"nodes": obj["nodes"], "edges": obj.get("edges", [])}
        for value in obj.values():
            found = _find_graph(value)
            if found is not None:
                return found
    elif isinstance(obj, list):
        for value in obj:
            found = _find_graph(value)
            if found is not None:
                return found
    return None


def _iter_json_objects(text: str):
    """Yield top-level balanced ``{...}`` substrings (brace-aware, string-aware)."""
    i, n = 0, len(text)
    while i < n:
        if text[i] != "{":
            i += 1
            continue
        depth, instr, esc, start, j = 0, False, False, i, i
        while j < n:
            ch = text[j]
            if instr:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    instr = False
            elif ch == '"':
                instr = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    yield text[start:j + 1]
                    i = j + 1
                    break
            j += 1
        else:
            return


def parse_graph(text: str) -> dict:
    """Extract and normalize a graph object from raw LLM text."""
    if not text or not text.strip():
        raise ValueError(
            "empty LLM response — the model returned nothing. Two common causes: "
            "(1) a reasoning model whose output limit is consumed by hidden reasoning "
            "(finish_reason=length, content empty) — do not set llm.max_tokens, leave 0; "
            "(2) the prompt material does not fit the model's context window — lower "
            "llm.max_context_chars (session budget)")

    candidates: list[str] = []
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fenced:
        candidates.append(fenced.group(1))
    candidates.append(text.strip())
    # R34: the graph may be wrapped in prose/analysis. Prefer the largest balanced
    # {...} object (string-aware) before falling back to a naive first{..last} slice.
    for obj in sorted(_iter_json_objects(text), key=len, reverse=True):
        candidates.append(obj)
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        candidates.append(text[start:end + 1])

    for candidate in candidates:
        try:
            data = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        found = _find_graph(data)
        if found is not None:
            return _normalize(found)

    if '"error"' in text or "'error'" in text:
        raise ValueError(f"LLM returned an error object: {text.strip()[:400]!r}")
    raise ValueError(f"could not parse a graph from the LLM response: {text.strip()[:400]!r}")


def _normalize(graph: dict) -> dict:
    nodes = []
    for n in graph.get("nodes", []):
        if not (isinstance(n, dict) and n.get("id")):
            continue
        canon = _canon_node_type(n.get("type"))
        if canon and canon != n.get("type"):
            n = {**n, "type": canon}          # R34: canonicalize mis-cased/synonym types
        nodes.append(n)
    edges = []
    for e in graph.get("edges", []):
        if not (isinstance(e, dict) and e.get("source") and e.get("target") and e.get("type")):
            continue
        canon = _canon_edge_type(e.get("type"))
        if canon and canon != e.get("type"):
            e = {**e, "type": canon}
        edges.append(e)
    return {"nodes": nodes, "edges": edges}


def _try_parse(text: str) -> tuple[dict | None, str | None]:
    try:
        graph = parse_graph(text)
    except ValueError as exc:
        return None, str(exc)
    if not graph["nodes"]:
        return None, "the model returned an empty graph (no `nodes`)"
    return graph, None


# Metamodel vocabularies for agent-side validation.
# MIRROR of backend/metamodel.py (kept in sync; the agent image cannot import backend).
NODE_TYPES = {
    "System", "Container", "Component", "Module", "Actor", "ExternalSystem",
    "Interface", "Operation", "Message", "SchemaRef",
    "DataStore", "DataEntity", "Attribute",
    "StateMachine", "State", "Transition", "Event",
    "Process", "Activity", "Task", "Gateway", "Participant",
    "Role", "Permission", "Policy", "Principal", "Resource",
    "Node", "Environment", "Runtime", "InfraResource",
    "NFR", "SLO", "Constraint",
    "AggregationInterface", "Capability", "Decision", "Requirement", "Artifact", "Agent",
}
EDGE_TYPES = {
    "contains",
    "depends_on", "calls", "publishes", "subscribes", "reads", "writes",
    "exposes", "consumes", "implements", "realizes", "aggregates",
    "satisfies", "derived_from", "constrains", "verifies", "conflicts_with",
    "implemented_by", "tested_by", "deployed_as", "generated_from",
    "owns", "anchored_to", "governs", "allowed", "emits", "flows_to", "has", "deployed_on",
    "owned_by", "decided_by", "assigned_to",
}

# R34: mirror of backend/metamodel.py type canonicalization — accept the vocabulary
# case-insensitively and map common synonyms a weaker model emits.
_NODE_TYPE_ALIASES = {
    "person": "Actor", "user": "Actor", "service": "Container", "application": "Container",
    "app": "Container", "library": "Module", "package": "Module", "directory": "Module",
    "external_system": "ExternalSystem", "external": "ExternalSystem",
    "api": "Interface", "endpoint": "Interface", "schema": "SchemaRef",
    "database": "DataStore", "db": "DataStore", "store": "DataStore", "storage": "DataStore",
    "entity": "DataEntity", "table": "DataEntity", "field": "Attribute", "column": "Attribute",
    "state_machine": "StateMachine", "workflow": "Process", "flow": "Process", "step": "Task",
    "lane": "Participant", "host": "Node", "server": "Node", "machine": "Node",
    "env": "Environment", "infrastructure": "InfraResource", "req": "Requirement",
    "adr": "Decision", "file": "Artifact", "doc": "Artifact", "document": "Artifact",
}
_EDGE_TYPE_ALIASES = {
    "contain": "contains", "composition": "contains", "depends": "depends_on",
    "dependency": "depends_on", "uses": "depends_on", "call": "calls", "invoke": "calls",
    "publish": "publishes", "subscribe": "subscribes", "consume": "consumes",
    "read": "reads", "write": "writes", "expose": "exposes", "implement": "implements",
    "realize": "realizes", "aggregate": "aggregates", "satisfy": "satisfies",
    "constrain": "constrains", "verify": "verifies", "govern": "governs",
    "allow": "allowed", "emit": "emits", "flow_to": "flows_to", "flowsto": "flows_to",
    "own": "owns", "anchor": "anchored_to", "anchors": "anchored_to",
}
_NODE_TYPE_INDEX = {t.lower(): t for t in NODE_TYPES}
for _k, _v in _NODE_TYPE_ALIASES.items():
    _NODE_TYPE_INDEX.setdefault(_k.lower(), _v)
_EDGE_TYPE_INDEX = {t.lower(): t for t in EDGE_TYPES}
for _k, _v in _EDGE_TYPE_ALIASES.items():
    _EDGE_TYPE_INDEX.setdefault(_k.lower(), _v)


def _canon_node_type(value):
    return _NODE_TYPE_INDEX.get(value.strip().lower()) if isinstance(value, str) else None


def _canon_edge_type(value):
    return _EDGE_TYPE_INDEX.get(value.strip().lower()) if isinstance(value, str) else None



def validate_graph(graph: dict) -> list[str]:
    """Return a list of metamodel errors (empty list = valid)."""
    errors: list[str] = []
    nodes = graph.get("nodes") or []
    if not nodes:
        return ["`nodes` must be a non-empty array"]

    ids: set[str] = set()
    parents: dict[str, str | None] = {}
    for node in nodes:
        nid = node.get("id")
        if not nid:
            errors.append("node without `id`")
            continue
        if nid in ids:
            errors.append(f"duplicate node id: {nid}")
        ids.add(nid)
        if node.get("type") not in NODE_TYPES:
            errors.append(f"node {nid}: unknown type `{node.get('type')}`")
        parents[nid] = node.get("parent")

    for nid, parent in parents.items():
        if parent is not None and parent not in ids:
            errors.append(f"node {nid}: parent `{parent}` not found")

    roots = [nid for nid, parent in parents.items() if parent is None]
    if len(roots) != 1:
        errors.append(f"expected exactly one root `System`, found {len(roots)}")

    for edge in graph.get("edges") or []:
        if edge.get("source") not in ids:
            errors.append(f"edge source `{edge.get('source')}` not found")
        if edge.get("target") not in ids:
            errors.append(f"edge target `{edge.get('target')}` not found")
        if edge.get("type") not in EDGE_TYPES:
            errors.append(f"edge type `{edge.get('type')}` not allowed")
    return errors


def call_llm(llm: dict, messages: list[dict]) -> dict:
    """Call an OpenAI-compatible /chat/completions endpoint using only stdlib.

    Returns the assistant message as ``{"content": ..., "reasoning": ...}``.
    """
    # R11/A6: a deterministic scripted provider — no server needed. `llm["script"]`
    # is a list of assistant replies consumed in order; used for tests and
    # reproducible agentic runs (tool calls, then the graph).
    if llm.get("mode") == "script":
        script = list(llm.get("script") or [])
        index = int(llm.get("_script_index") or 0)
        item = script[index] if index < len(script) else ""
        llm["_script_index"] = index + 1
        return {"content": item if isinstance(item, str) else json.dumps(item), "reasoning": ""}

    import urllib.error
    import urllib.request

    url = str(llm.get("base_url", "")).rstrip("/") + "/chat/completions"
    # Лимит вывода задаём ТОЛЬКО если он настроен. У reasoning-моделей он покрывает
    # и скрытые рассуждения: маленький лимит съедается ими целиком, и content
    # приходит пустым (finish_reason=length). Без лимита сервер применяет свой
    # умолчательный, рассуждения успевают завершиться, и ответ приходит целиком.
    payload_body = {
        "model": llm.get("model", ""),
        "messages": messages,
        "temperature": 0,
        "stream": False,
    }
    if int(llm.get("max_tokens") or 0) > 0:
        payload_body["max_tokens"] = int(llm["max_tokens"])
    payload = json.dumps(payload_body).encode("utf-8")
    request = urllib.request.Request(url, data=payload, method="POST")
    request.add_header("Content-Type", "application/json")
    if llm.get("api_key"):
        request.add_header("Authorization", "Bearer " + str(llm["api_key"]))

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    # Ф12.2: наблюдаемость вызовов. Метрики живут в backend и есть только в
    # серверном образе — в песочнице агента импорт просто не удастся, и это ок.
    _started = time.time()
    _outcome = "ok"
    # Пустой ответ — известная особенность локальных серверов под нагрузкой:
    # повторяем запрос, а не роняем прогон «на пустом месте».
    retries = max(0, int(llm.get("empty_retries", 2)))
    data = {}
    for attempt in range(retries + 1):
        try:
            with opener.open(request, timeout=float(llm.get("timeout", 180))) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            _outcome = "error"
            detail = exc.read().decode("utf-8", "ignore")[:500]
            raise RuntimeError(f"LLM HTTP {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            _outcome = "error"
            raise RuntimeError(f"LLM connection failed: {exc.reason}") from exc
        except json.JSONDecodeError as exc:
            _outcome = "error"
            raise RuntimeError(f"LLM returned invalid JSON: {exc}") from exc
        message = ((data.get("choices") or [{}])[0].get("message") or {})
        if str(message.get("content") or "").strip() or attempt >= retries:
            break
        time.sleep(1.5 * (attempt + 1))
    try:
        pass
    finally:
        try:
            from backend import metrics as _metrics  # type: ignore
            _metrics.observe_llm(time.time() - _started, _outcome)
        except Exception:  # noqa: BLE001 - метрика не должна влиять на вызов
            pass

    try:
        message = data["choices"][0]["message"]
    except (KeyError, IndexError, TypeError) as exc:
        raise RuntimeError(f"unexpected LLM response: {json.dumps(data)[:500]}") from exc

    reasoning = message.get("reasoning") or message.get("reasoning_content") or ""
    return {"content": message.get("content") or "", "reasoning": reasoning}


def _slug(text: str) -> str:
    return re.sub(r"[^a-zA-Z0-9._-]+", "-", text).strip("-") or "item"


def mock_graph(repo_name: str, files: FileList) -> dict:
    """Deterministic graph from the file tree - lets the PoC run without an LLM."""
    from pathlib import Path

    name = repo_name or "app"
    nodes: list[dict] = [{
        "id": "sys://app",
        "type": "System",
        "name": name,
        "parent": None,
        "description": f"Root system reconstructed from {name} (mock mode).",
        "evidence": [],
    }]
    edges: list[dict] = []
    seen_edges: set[tuple[str, str]] = set()
    file_to_component: dict[str, str] = {}

    for path, _ in files:
        parts = Path(path).parts
        top = parts[0] if len(parts) > 1 else "(root)"
        container_id = f"container://app/{_slug(top)}"
        if not any(n["id"] == container_id for n in nodes):
            nodes.append({
                "id": container_id,
                "type": "Container",
                "name": top,
                "parent": "sys://app",
                "description": f"Directory `{top}`.",
                "evidence": [top + "/"],
            })
        component_id = f"component://app/{_slug(path)}"
        nodes.append({
            "id": component_id,
            "type": "Component",
            "name": Path(path).name,
            "parent": container_id,
            "description": f"Source file `{path}`.",
            "evidence": [path],
        })
        file_to_component[path] = component_id

    stems = {Path(p).stem: cid for p, cid in file_to_component.items()}
    for path, content in files:
        src = file_to_component[path]
        for line in content.splitlines():
            stripped = line.strip()
            if not stripped.startswith(("import ", "from ", "require(", "#include", "using ")):
                continue
            for stem, cid in stems.items():
                if stem and len(stem) > 2 and stem in stripped and cid != src:
                    key = (src, cid)
                    if key not in seen_edges:
                        seen_edges.add(key)
                        edges.append({
                            "source": src,
                            "target": cid,
                            "type": "depends_on",
                            "description": stripped[:80],
                            "evidence": [path],
                        })

    return {"nodes": nodes, "edges": edges}


def _validate_via_tool(url: str, graph: dict) -> list[str]:
    """Call the formal validation tool over HTTP; return the error list."""
    import urllib.request

    data = json.dumps({"graph": graph}).encode("utf-8")
    request = urllib.request.Request(url, data=data, method="POST")
    request.add_header("Content-Type", "application/json")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(request, timeout=30) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    return list((payload.get("validation") or {}).get("errors") or [])


def _validate(llm: dict, graph: dict, emit=None) -> list[str]:
    """Prefer the formal validation tool; fall back to the local validator."""
    url = llm.get("validate_url")
    if url:
        try:
            return _validate_via_tool(url, graph)
        except Exception as exc:  # noqa: BLE001 - fall back to the local validator
            if emit is not None:
                emit("error", f"formal validator unreachable ({exc}); "
                              "using the weaker local validator")
            return validate_graph(graph)
    if emit is not None:
        emit("error", "no formal validator configured; using the weaker local validator")
    return validate_graph(graph)


# R11/A1.3: agent tools. The model may answer with a tool request instead of the
# graph; the loop executes it and feeds a compact result back. Read-only repo
# tools (`list/read/search`) plus incremental graph edits (`graph_apply`).
_TOOL_NAMES = {"list", "read", "search", "req_extract", "graph_apply",
               "repo_map", "symbol_def", "symbol_ref", "deps"}

# R11/A1.4: a dependency-free symbol map (regex per language) so the agent can
# see structure and pick files to read, instead of stuffing the whole repo.
_EXT_DEFS = {
    "py": re.compile(r"^\s*(?:async\s+)?(?:def|class)\s+([A-Za-z_]\w*)", re.M),
    "js": re.compile(r"^\s*(?:export\s+)?(?:async\s+)?(?:function|class)\s+([A-Za-z_$][\w$]*)"
                     r"|^\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=", re.M),
    "go": re.compile(r"^\s*func\s+(?:\([^)]*\)\s*)?([A-Za-z_]\w*)", re.M),
    "java": re.compile(r"^\s*(?:public|private|protected)?\s*(?:static\s+)?(?:final\s+)?"
                       r"(?:class|interface|enum)\s+([A-Za-z_]\w*)", re.M),
    "rb": re.compile(r"^\s*(?:def|class|module)\s+([A-Za-z_]\w*[!?]?)", re.M),
    "rs": re.compile(r"^\s*(?:pub\s+)?(?:fn|struct|enum|trait)\s+([A-Za-z_]\w*)", re.M),
}
for _alias in ("jsx", "tsx", "mjs", "cjs", "ts"):
    _EXT_DEFS[_alias] = _EXT_DEFS["js"]


def _symbols(content: str, ext: str) -> list[str]:
    rx = _EXT_DEFS.get(ext)
    if not rx:
        return []
    names: list[str] = []
    for m in rx.finditer(content or ""):
        names.append(next((g for g in m.groups() if g), ""))
    return [n for n in names if n]


def _imports_of(content: str) -> list[str]:
    imps: set[str] = set()
    for a, b in re.findall(r"^\s*(?:from\s+([\w.]+)\s+import|import\s+([\w.]+))", content or "", re.M):
        imps.add(a or b)
    for spec in re.findall(r"(?:from\s+|require\(\s*)['\"]([^'\"]+)['\"]", content or ""):
        imps.add(spec)
    return sorted(imps)


def _json_candidates(text: str):
    yield text
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        yield text[start:end + 1]
    import re as _re
    for block in _re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", text, _re.S):
        yield block


def _parse_tool(text: str):
    """Return {"tool": name, "args": {...}} if the reply is a tool request."""
    if not text:
        return None
    for candidate in _json_candidates(text):
        try:
            obj = json.loads(candidate)
        except Exception:  # noqa: BLE001 - keep scanning candidates
            continue
        if isinstance(obj, dict) and isinstance(obj.get("tool"), str) and obj["tool"] in _TOOL_NAMES:
            return {"tool": obj["tool"], "args": obj.get("args") or {}}
    return None


def _run_tool(name: str, args: dict, files: FileList) -> dict:
    """Execute a read-only tool over the already-collected sources."""
    by_path = {str(p): str(c or "") for p, c in files}
    if name == "list":
        prefix = str(args.get("prefix") or "")
        return {"files": sorted(p for p in by_path if p.startswith(prefix))[:200]}
    if name == "read":
        path = str(args.get("path") or "")
        content = by_path.get(path)
        if content is None:
            content = next((c for p, c in by_path.items() if p.endswith(path)), None) if path else None
        if content is None:
            return {"error": f"file not found: {path}"}
        start = int(args.get("start") or 0)
        lines = max(1, min(int(args.get("lines") or 100), 100))
        return {"path": path, "start": start, "lines": content.splitlines()[start:start + lines]}
    if name == "search":
        query = str(args.get("query") or "").lower()
        hits = [p for p, c in sorted(by_path.items()) if query and query in c.lower()]
        return {"matches": hits[:50]}
    if name == "req_extract":
        # R11/A5: requirement-like lines for design-from-description
        pattern = re.compile(r"(?i)\b(should|must|shall|required|должен|должна|должно|"
                             r"нужно|требуется|требование)\b")
        out = []
        for path, content in sorted(by_path.items()):
            for line in content.splitlines():
                text = line.strip()
                if text and pattern.search(text):
                    out.append({"path": path, "text": text[:200]})
        return {"requirements": out[:100]}
    if name == "repo_map":
        out = []
        for path, content in sorted(by_path.items()):
            names = _symbols(content, os.path.splitext(path)[1].lower().lstrip("."))
            if names:
                out.append({"path": path, "symbols": names[:8], "lines": len(content.splitlines())})
        out.sort(key=lambda s: (-len(s["symbols"]), s["path"]))
        return {"map": out[:80], "files": len(by_path)}
    if name == "symbol_def":
        sym = str(args.get("name") or "")
        if not sym:
            return {"error": "name required"}
        rx = re.compile(r"\b(?:def|class|function|interface|type|enum|struct|func)\s+" + re.escape(sym) + r"\b")
        return {"definitions": [p for p, c in sorted(by_path.items()) if rx.search(c)][:50]}
    if name == "symbol_ref":
        sym = str(args.get("name") or "")
        if not sym:
            return {"error": "name required"}
        rx = re.compile(r"\b" + re.escape(sym) + r"\b")
        return {"references": [p for p, c in sorted(by_path.items()) if rx.search(c)][:50]}
    if name == "deps":
        path = str(args.get("path") or "")
        content = by_path.get(path) or next((c for p, c in by_path.items() if p.endswith(path)), "")
        return {"path": path, "imports": _imports_of(content)[:50]}
    return {"error": f"unknown tool: {name}"}


def _tool_result_text(name: str, result: dict) -> str:
    return (f"Tool `{name}` result:\n" + json.dumps(result, ensure_ascii=False)[:6000]
            + "\nContinue; when you have enough, reply with ONLY the graph JSON "
              '{"nodes": [...], "edges": [...]}.')


def _apply_ops(graph: dict, operations: list, url: str) -> tuple[dict, dict]:
    """Apply edit ops to the working graph: in-process gate, else the host tool."""
    if not operations:
        return graph, {"applied": []}
    try:
        from backend.edit import apply_operations  # noqa: PLC0415 - only on the local runner
        new_graph, applied = apply_operations(graph, operations)
        return new_graph, {"applied": applied}
    except Exception:  # noqa: BLE001 - backend absent (sandbox): use the host tool
        pass
    if not url:
        return graph, {"error": "no graph_apply_url configured"}
    import urllib.request
    try:
        data = json.dumps({"graph": graph, "operations": operations}).encode("utf-8")
        request = urllib.request.Request(url, data=data, method="POST")
        request.add_header("Content-Type", "application/json")
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(request, timeout=30) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        return (body.get("graph") or graph,
                {"applied": body.get("applied"), "validation": body.get("validation")})
    except Exception as exc:  # noqa: BLE001 - surface to the model
        return graph, {"error": f"graph service error: {exc}"}


class Session:
    """Continuous LLM conversation for one run (Ф3.10).

    The collected sources are sent **once** (the first request); every later
    request is a short user message appended to the same conversation, so the
    model keeps its context (and, for a local server, its prompt cache) instead
    of receiving the whole repository again per pass.
    """

    def __init__(self, repo_name: str, files: FileList, llm: dict, on_event=None):
        self.repo_name = repo_name
        self.files = files
        self.llm = llm
        self.emit = on_event or (lambda *_a: None)
        self.retrieval = bool(llm.get("retrieval"))   # R11/A7: map + tools, not full source
        self.messages: list[dict] = []
        self.working_graph: dict = {"nodes": [], "edges": []}   # R11/A1.3 graph_apply target
        self.llm_calls = 0                                       # R11/A6 metrics
        self.used_tokens = 0                                     # R11/A6.2 approx token spend
        self._chars = 0

    def reset_keep_base(self) -> None:
        """R11: keep only the opening (base) message between passes.

        A single conversation reused by every aspect pass accumulates the whole
        run and eventually hits the context budget (then `_fit` silently trims).
        Dropping the intermediate chatter before each pass keeps the request
        bounded (base material + this one pass) so no silent trimming is needed.
        """
        if len(self.messages) > 1:
            self.messages = self.messages[:1]

    def _fit(self) -> None:
        """Keep the conversation inside the context budget (Ф3.11).

        A long run accumulates the base prompt (with the sources) plus every
        aspect pass and its repairs; left alone it exceeds the model window
        ("ran out of context space"). We drop the oldest exchanges, keep the
        newest ones, and finally cap the first message — so every request fits.
        """
        budget = int(self.llm.get("max_context_chars") or 0)
        if not budget or not self.messages:
            return
        size = lambda msgs: sum(len(m.get("content") or "") for m in msgs)
        before = size(self.messages)
        if before <= budget:
            return
        suffix = "\n[sources truncated to fit the context budget]"
        # What must survive is the *material*: the opening sources, and the newest
        # request (an aspect prompt carries its own sources). The middle of a long
        # run is stale chatter. Dropping the newest message instead — which the
        # previous rule did once the tail grew past the budget — left the model
        # with a stub and made an aspect pass return an empty graph.
        if len(self.messages) <= 3:
            keep = [dict(m) for m in self.messages]
        else:
            # R11/A4.2: keep a condensed-memory marker so the model knows material
            # dropped out, instead of silently losing the middle of the run.
            dropped = len(self.messages) - 3
            keep = [dict(self.messages[0]),
                    {"role": "user", "content": f"[condensed: {dropped} earlier turn(s) dropped to fit the context]"}]
            keep += [dict(m) for m in self.messages[-2:]]
        # cap the material first, then the newest, then the middle, until it fits
        order = [0] + [i for i in range(len(keep) - 1, 0, -1)]
        for index in order:
            if size(keep) <= budget:
                break
            rest = size([m for i, m in enumerate(keep) if i != index])
            keep[index]["content"] = ((keep[index].get("content") or "")[:max(200, budget - rest - len(suffix))]
                                      + suffix)
        self.messages = keep
        self.emit("status", f"session context trimmed: {before} → {size(self.messages)} chars (budget {budget})")

    def ask(self, prompt: str, include_files: bool = False) -> dict:
        emit = self.emit
        llm = self.llm

        if llm.get("mode") == "mock":
            emit("reasoning", "mock mode: building the graph from the file tree")
            graph = mock_graph(self.repo_name, self.files)
            emit("status", f"validated graph: {len(graph['nodes'])} nodes, {len(graph['edges'])} edges, ok")
            emit("status", f"metrics: llm_calls=0 tool_steps=0 tokens=0 "
                           f"nodes={len(graph['nodes'])} edges={len(graph['edges'])}")
            return graph

        max_repairs = int(llm.get("max_repairs", 3))
        if include_files or not self.messages:
            self.messages = self.messages + build_messages(prompt, self.files, retrieval=self.retrieval)
        else:
            self.messages = self.messages + [{"role": "user", "content": prompt}]
        self._fit()   # every request must fit the context budget
        emit("status", f"calling the LLM ({llm.get('model', '?')}); up to {max_repairs} repair attempt(s)")

        graph = None
        errors: list[str] = []
        content = ""
        attempt = 0
        tool_steps = 0
        max_tools = int(llm.get("max_tool_steps", 8))
        max_calls = int(llm.get("max_llm_calls") or 0)
        try:
            budget_tokens = int(llm.get("max_tokens_budget") or 0)
        except (TypeError, ValueError):
            budget_tokens = 0
        while True:
            if max_calls and self.llm_calls >= max_calls:
                raise ValueError(f"LLM call budget exceeded ({self.llm_calls}/{max_calls}); "
                                 "raise llm.max_llm_calls or reduce passes")
            message = call_llm(llm, self.messages)
            self.llm_calls += 1
            content = message.get("content") or ""
            if message.get("reasoning"):
                emit("reasoning", message["reasoning"])
            if content:
                emit("output", content)

            # R11/A6.2: approximate token budget (chars/4); each call resends the
            # history, so the spend reflects real prompt growth.
            self._chars += sum(len(str(m.get("content") or "")) for m in self.messages) + len(content)
            self.used_tokens = self._chars // 4
            if budget_tokens and self.used_tokens > budget_tokens:
                raise ValueError(f"token budget exceeded (~{self.used_tokens}/{budget_tokens}); "
                                 "raise llm.max_tokens_budget")

            # R11/A1.3: the model may request a tool instead of emitting the graph
            tool = _parse_tool(content)
            if tool is not None and tool_steps < max_tools:
                tool_steps += 1
                emit("status", f"tool `{tool['tool']}` ({tool_steps}/{max_tools})")
                allowed = llm.get("allowed_tools")
                if allowed is not None and tool["tool"] not in allowed:
                    emit("status", f"tool `{tool['tool']}` denied by policy")
                    result = {"error": f"tool `{tool['tool']}` is not permitted"}
                elif tool["tool"] == "graph_apply":
                    operations = (tool.get("args") or {}).get("operations") or []
                    self.working_graph, info = _apply_ops(self.working_graph, operations,
                                                          self.llm.get("graph_apply_url"))
                    emit("status", f"graph_apply: {len(info.get('applied') or [])} op(s); "
                                   f"nodes {len(self.working_graph['nodes'])}")
                    result = {"applied": info.get("applied"), "validation": info.get("validation"),
                              "error": info.get("error")}
                else:
                    result = _run_tool(tool["tool"], tool.get("args") or {}, self.files)
                self.messages = self.messages + [
                    {"role": "assistant", "content": content[:2000]},
                    {"role": "user", "content": _tool_result_text(tool["tool"], result)},
                ]
                self._fit()
                continue

            graph, error = _try_parse(content)
            errors = [error] if graph is None else _validate(llm, graph, emit)
            if not errors:
                break

            emit("error", f"validation ({attempt + 1}/{max_repairs + 1}): " + "; ".join(errors[:6]))
            if attempt >= max_repairs:
                break
            attempt += 1
            emit("status", f"refining graph ({attempt}/{max_repairs}) to fix {len(errors)} issue(s)")
            self.messages = self.messages + [
                {"role": "assistant", "content": content[:4000]},
                {
                    "role": "user",
                    "content": REPAIR_INSTRUCTION + "\nFix these issues:\n- " + "\n- ".join(errors[:12]),
                },
            ]

        if graph is None and (self.working_graph.get("nodes")):
            candidate = self.working_graph
            candidate_errors = _validate(llm, candidate, emit)
            if not candidate_errors:
                graph, errors = candidate, []
                emit("status", f"graph assembled via tools: {len(candidate['nodes'])} nodes, "
                               f"{len(candidate['edges'])} edges, ok")

        if graph is None:
            raise ValueError(
                f"invalid architecture graph from the LLM: {errors[0] if errors else 'unknown'}. "
                f"Raw response snippet: {content[:600]!r}"
            )
        if errors:
            emit("error", "graph still has issues after repair: " + "; ".join(errors[:6]))
        else:
            emit("status", f"validated graph: {len(graph['nodes'])} nodes, {len(graph['edges'])} edges, ok")
        emit("status", f"metrics: llm_calls={self.llm_calls} tool_steps={tool_steps} "
                       f"tokens≈{self.used_tokens} nodes={len(graph['nodes'])} edges={len(graph['edges'])}")
        return graph


def run(prompt: str, repo_name: str, files: FileList, llm: dict, on_event=None) -> dict:
    """One-shot reconstruction (single request) with agent-side validation.

    ``on_event(kind, text)`` (optional) receives live activity: ``status``,
    ``reasoning``, ``output``, ``log``, ``error``.
    """
    return Session(repo_name, files, llm, on_event).ask(prompt, include_files=True)
