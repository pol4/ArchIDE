"""Repository resolution and agent execution.

Pipeline:
  repo address -> collect + compress sources -> build prompt -> run agent -> graph

Agents run in the Docker sandbox using a **network job protocol** (no bind
mounts): the host serves the repo tarball, prompt and constraints from the
sandbox endpoints, the container streams activity events back, and uploads the
resulting graph. All agents reach the LLM through the ArchIDE LLM gateway.

When a ``run`` object is provided, the pipeline emits live events and honours
cancellation.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
import uuid
from pathlib import Path

from . import agents, config as config_mod, gateway, processors, runtime, sandbox
from .compress import compress
from .context import collect_files, token_count, recent_files
from .merge import merge_graphs, coverage_targets, coverage_report, next_steps
from .seed import seed_structure


def _name_tokens(name) -> set:
    """Normalised name tokens for container de-duplication (drops generic words)."""
    stop = {"service", "the", "and", "of", "app", "module", "system", "platform"}
    return {t for t in re.split(r"[^a-z0-9]+", str(name).lower()) if t and t not in stop}


def _merge_seed_floor(graph: dict, seed: dict) -> tuple[dict, int]:
    """R11/A2.4: keep the deterministic seed's Containers and InfraResource nodes.

    The LLM base pass tends to replace the seeded C4 skeleton with its own (coarser)
    containers; on a K8s-centric repository the deployable services and infra
    (sidecars/batch) only exist in manifests, which the seed reads. Re-attach the seed
    Containers/InfraResource the graph lacks (de-duplicated per type by normalised name
    tokens, under the graph's System) so the deterministic floor is preserved.
    """
    keep = {"Container", "InfraResource"}
    nodes = list(graph.get("nodes") or [])
    system = next((n for n in nodes if n.get("type") == "System"), None)
    if system is None:
        return graph, 0
    ids = {n.get("id") for n in nodes}
    # existing containers/infra by id -> name tokens, for de-duplication AND so a dropped
    # seed node can be aliased to the equivalent graph node (its edges then survive).
    existing: dict[str, set] = {}
    for n in nodes:
        if n.get("type") in keep:
            existing.setdefault(n["id"], _name_tokens(n.get("name")))
    alias: dict[str, str] = {}
    added = 0
    for sn in seed.get("nodes") or []:
        st = sn.get("type")
        if st not in keep or sn.get("id") in ids:
            continue
        tok = _name_tokens(sn.get("name"))
        if not tok:
            continue
        match = next((gid for gid, gt in existing.items() if gt and (tok <= gt or gt <= tok)), None)
        if match is not None:
            alias[sn["id"]] = match          # same service under a different name
            continue
        existing[sn["id"]] = tok
        ids.add(sn["id"])
        nodes.append({**sn, "parent": system["id"]})
        added += 1
    # R11/A2.5 (ADR-0023): inter-service relationships must be **trustworthy** — i.e.
    # derived from standard deployment artifacts (the seed), never fabricated by the LLM.
    # Keep the seed's evidence-backed service→service edges (remapping aliased endpoints)
    # and DROP inter-container relies_on/calls edges that are not corroborated.
    trusted: set[tuple[str, str]] = set()
    for e in seed.get("edges") or []:
        if e.get("type") not in ("depends_on", "calls"):
            continue
        src = alias.get(e.get("source"), e.get("source"))
        dst = alias.get(e.get("target"), e.get("target"))
        if src != dst and src in existing and dst in existing:
            trusted.add((src, dst))
    ntype = {n.get("id"): n.get("type") for n in nodes}

    def _inter_service(e) -> bool:
        return ntype.get(e.get("source")) in keep and ntype.get(e.get("target")) in keep

    edges: list[dict] = []
    ekeys: set[tuple] = set()
    for e in graph.get("edges") or []:
        if _inter_service(e) and e.get("type") in ("depends_on", "calls") \
                and (e.get("source"), e.get("target")) not in trusted:
            continue                       # fabricated inter-service edge — drop
        edges.append(e)
        ekeys.add((e.get("source"), e.get("target"), e.get("type")))
    for src_dst in sorted(trusted):
        key = (src_dst[0], src_dst[1], "depends_on")
        if key not in ekeys:
            ekeys.add(key)
            edges.append({"source": src_dst[0], "target": src_dst[1], "type": "depends_on"})
            added += 1
    if not added and len(edges) == len(graph.get("edges") or []):
        return graph, 0
    return {"nodes": nodes, "edges": edges}, added

# R11/A4: agent modes. `None` -> all tools; a list restricts the tool set.
MODE_TOOLS = {
    "reconstruct": None,
    "design": None,
    "plan": ["list", "read", "search", "repo_map", "symbol_def", "symbol_ref", "deps", "req_extract"],
    "explore": ["list", "read", "search", "req_extract"],
    "verify": ["list", "read", "search"],
}


def mode_tools(mode: str):
    return MODE_TOOLS.get(str(mode or "reconstruct"), None)
from .prompt import build_aspect_prompt, build_design_prompt, build_prompt
from .runtime import CancelledError

BASE = Path(__file__).resolve().parent.parent
_URL_PREFIXES = ("http://", "https://", "git@", "ssh://", "git://")
CLI_OUTPUT = "/work/archide/graph.json"


def model_name_for(repo: str) -> str:
    """Derive a loadable model name from a repository address or path.

    Strips a trailing ``.git`` (``.../ArchIDE.git`` -> ``ArchIDE``) so the saved
    model can be loaded by its plain project name in the UI.
    """
    name = Path(str(repo or "").rstrip("/")).name
    if name.endswith(".git"):
        name = name[:-4]
    return name or "model"


def _local_validate_url() -> str:
    """Formal-validator URL the in-process local runner must use.

    Prefers the server's loopback base: ``runtime.PUBLIC_BASE`` may point at
    ``host.docker.internal``, which only resolves inside a container, so using
    it from the host would fail and silently degrade to the weak local validator.
    """
    base = runtime.LOCAL_BASE or runtime.PUBLIC_BASE
    return base.rstrip("/") + "/api/validate" if base else ""


def resolve_repo(repo: str) -> tuple[Path, tempfile.TemporaryDirectory | None]:
    repo = (repo or "").strip()
    if not repo:
        raise ValueError("repository address is empty")

    is_url = repo.startswith(_URL_PREFIXES) or repo.endswith(".git")
    if is_url:
        tmp = tempfile.TemporaryDirectory(prefix="archide-repo-")
        name = model_name_for(repo)
        dest = Path(tmp.name) / (name if name != "model" else "repo")
        try:
            proc = subprocess.run(
                ["git", "clone", "--depth", "1", repo, str(dest)],
                capture_output=True,
                text=True,
                timeout=600,
            )
        except subprocess.TimeoutExpired:
            tmp.cleanup()
            raise RuntimeError("git clone timed out after 600s")
        if proc.returncode != 0:
            tmp.cleanup()
            raise RuntimeError(f"git clone failed: {proc.stderr.strip()[-500:]}")
        return dest, tmp

    path = Path(repo).expanduser().resolve()
    if not path.exists():
        raise FileNotFoundError(f"local path not found: {repo}")
    if not path.is_dir():
        raise NotADirectoryError(f"not a directory: {repo}")
    return path, None


def _ignore_digest(repo: Path) -> str:
    """sha256 over the repository's own ignore files (for pinning, G1/ADR-0029)."""
    digest = hashlib.sha256()
    for name in (".archideignore", ".ignore", ".gitignore"):
        path = repo / name
        if path.is_file():
            digest.update(name.encode("utf-8"))
            digest.update(b"\0")
            digest.update(path.read_bytes())
            digest.update(b"\0")
    return digest.hexdigest()


def _trust_ignore(is_remote: bool, ctx_cfg: dict, repo: Path) -> tuple[bool, str]:
    """Whether the repository's own ignore files may be trusted (G1/ADR-0029).

    A cloned (remote) repository's ignore files are **not** trusted unless the
    operator opts in; a pinned content hash must then match. Local checkouts are trusted.
    """
    if not is_remote:
        return True, "local"
    if not ctx_cfg.get("trust_remote_ignore"):
        return False, "remote-untrusted"
    pin = str(ctx_cfg.get("trusted_ignore_sha256") or "").strip()
    if pin and _ignore_digest(repo) != pin:
        return False, "remote-hash-mismatch"
    return True, "remote-trusted"


def _budget_meta(raw_files, ctx_cfg: dict, emit) -> dict:
    """G1/ADR-0026: approximate token count plus an optional context budget check.

    Warns (event) when ``context.token_budget`` is exceeded, and fails the run
    when ``context.token_budget_strict`` is set. Returns the numbers to record in
    the run meta.
    """
    tokens = token_count(raw_files)
    budget = int(ctx_cfg.get("token_budget", 0) or 0)
    over = bool(budget and tokens > budget)
    if over:
        emit("error", f"context token budget exceeded: ~{tokens} tokens > budget {budget}")
        if ctx_cfg.get("token_budget_strict"):
            raise RuntimeError(f"context token budget exceeded: ~{tokens} > {budget} tokens")
    return {"tokens": tokens, "token_budget": budget, "over_budget": over}


def _constraints(ctx_cfg: dict, files: int) -> dict:
    return {
        "max_chars": int(ctx_cfg.get("max_chars", 400000)),
        "compress_at": float(ctx_cfg.get("compress_at", 0.8)),
        "strategy": str(ctx_cfg.get("strategy", "extract")),
        "files": files,
    }


def _run_aspect_passes_parallel(agent, repo_path, code_files, graph, ctx_cfg, llm, cfg, run, emit,
                                max_repairs, output_path):
    """R11/A4++: run aspect subagents in parallel, merge serially through the gate.

    H2: one subagent per **(aspect, scope)** — each gets a bounded ``scope_summary``,
    never the whole graph.
    """
    from . import scope as scope_mod
    from .aspect_pass import enforce_aspect, graph_summary, select_files
    from .graph_schema import validate_graph
    from .metamodel import ANCHORS, ASPECTS
    from .parallel import run_aspects_parallel

    max_nodes = int(ctx_cfg.get("aspect_max_nodes", 0) or 0)
    skip_existing = bool(ctx_cfg.get("aspect_skip_existing", True))
    skip_min = int(ctx_cfg.get("aspect_skip_min", 1) or 1)
    workers = int(ctx_cfg.get("aspect_workers", 4) or 4)
    scope_max = int(ctx_cfg.get("aspect_scope_max", 40) or 40)
    scope_chars = int(ctx_cfg.get("aspect_scope_chars", 40000) or 40000)

    prompts: dict[str, str] = {}       # key "<aspect>|<scope>" -> prompt
    aspect_of: dict[str, str] = {}     # key -> aspect
    for aspect in ctx_cfg.get("aspect_list") or []:
        spec = ASPECTS.get(aspect)
        if not spec:
            emit("error", f"aspect pass `{aspect}` skipped: unknown aspect")
            continue
        existing = sum(1 for n in graph.get("nodes") or [] if n.get("type") in set(spec["node_types"]))
        if skip_existing and existing >= skip_min:
            emit("status", f"aspect `{aspect}`: already covered ({existing} element(s)), skipped")
            continue
        anchors = {t: sorted(ANCHORS.get(t) or []) for t in spec["node_types"] if ANCHORS.get(t)}
        anchor_kinds: set = set()
        for _t in spec["node_types"]:
            anchor_kinds |= set(ANCHORS.get(_t) or ())
        keep_types = set(spec["node_types"]) | anchor_kinds | {"System", "Container", "Component", "Module"}
        relevant = select_files(aspect, code_files, int(ctx_cfg.get("max_chars", 400000) or 400000))
        scopes = scope_mod.aspect_scopes(graph.get("nodes") or [], spec, max_scopes=scope_max) or [None]
        for sc in scopes:
            scope_id = sc["id"] if sc else None
            summary = (scope_mod.scope_summary(graph, scope_id, max_chars=scope_chars, keep_types=keep_types)
                       if scope_id else graph_summary(graph, aspect, ASPECTS))
            key = f"{aspect}|{scope_id or ''}"
            prompts[key] = build_aspect_prompt(repo_path.name, aspect, spec["node_types"],
                                               spec.get("edge_types") or [], anchors, summary, max_repairs,
                                               relevant_sources=relevant,
                                               retrieval=bool(llm.get("retrieval")), scope=scope_id)
            aspect_of[key] = aspect

    def run_one(key: str):
        aspect = aspect_of[key]
        emit("status", f"aspect pass `{aspect}`: reconstructing (parallel)…")
        sub = LocalSession(agent, repo_path.name, code_files, cfg, run, emit)
        try:
            candidate, _meta = _run_pass(agent, f"aspect:{aspect}", repo_path.name, code_files,
                                         _constraints(ctx_cfg, len(code_files)), max_repairs, None,
                                         llm, "local", cfg, run, emit, prompt=prompts[key], session=sub)
            return candidate
        finally:
            try:
                sub.close()
            except Exception:  # noqa: BLE001 - closing is best-effort
                pass

    def merge(current, key, candidate):
        aspect = aspect_of[key]
        merged, report = enforce_aspect(current, candidate, aspect, ASPECTS, max_nodes=max_nodes)
        merged, validation = _salvage_aspect(merged, aspect, emit)
        if not validation["ok"]:
            emit("error", f"aspect pass `{aspect}` rejected (invalid graph): "
                          + "; ".join(validation["errors"][:4]))
            return current, {"added_nodes": [], "added_edges": [], "skipped": [], "capped": []}
        emit("status", f"aspect `{aspect}`: +{len(report['added_nodes'])} nodes, "
                       f"+{len(report['added_edges'])} edges")
        return merged, report

    graph, _reports = run_aspects_parallel(graph, list(prompts), run_one, merge, max_workers=workers, on_event=emit)
    return graph


def _run_aspect_passes(agent, repo_path, code_files, graph, ctx_cfg, llm, runner, cfg, run, emit,
                       max_repairs, output_path, session=None):
    """Reconstruct each remaining aspect as its own small, checked step (Ф3.5)."""
    from . import scope as scope_mod
    from .aspect_pass import enforce_aspect, graph_summary, select_files
    from .graph_schema import validate_graph
    from .metamodel import ANCHORS, ASPECTS

    # R11/A4++: opt-in parallel subagents (local runner only; default is sequential)
    if ctx_cfg.get("aspect_parallel") and session is not None and runner != "docker":
        return _run_aspect_passes_parallel(agent, repo_path, code_files, graph, ctx_cfg, llm, cfg, run,
                                           emit, max_repairs, output_path)

    max_nodes = int(ctx_cfg.get("aspect_max_nodes", 0) or 0)
    skip_existing = bool(ctx_cfg.get("aspect_skip_existing", True))
    scope_max = int(ctx_cfg.get("aspect_scope_max", 40) or 40)
    scope_chars = int(ctx_cfg.get("aspect_scope_chars", 40000) or 40000)
    for aspect in ctx_cfg.get("aspect_list") or []:
        spec = ASPECTS.get(aspect)
        if not spec:
            emit("error", f"aspect pass `{aspect}` skipped: unknown aspect")
            continue
        # Ф3.7: an aspect the graph already carries is not rebuilt
        existing = sum(1 for n in graph.get("nodes") or [] if n.get("type") in set(spec["node_types"]))
        if skip_existing and existing >= int(ctx_cfg.get("aspect_skip_min", 1) or 1):
            emit("status", f"aspect `{aspect}`: already covered ({existing} element(s)), skipped")
            continue
        emit("status", f"aspect pass `{aspect}`: reconstructing…")
        anchors = {t: sorted(ANCHORS.get(t) or []) for t in spec["node_types"] if ANCHORS.get(t)}
        # Ф3.6: hand the pass only the relevant sources
        relevant = select_files(aspect, code_files, int(ctx_cfg.get("max_chars", 400000) or 400000))
        emit("status", f"aspect `{aspect}`: {len(relevant)} relevant source file(s) selected")
        # H2: run the pass per C4 scope over a *bounded* scope summary, never over
        # the whole graph (that is what blew the context budget on large repos).
        scopes = scope_mod.aspect_scopes(graph.get("nodes") or [], spec, max_scopes=scope_max)
        if not scopes:
            scopes = [None]   # no C4 scope found: fall back to a single bounded pass
        # what one scope may show: the aspect's own types + the kinds it anchors to
        anchor_kinds: set = set()
        for _t in spec["node_types"]:
            anchor_kinds |= set(ANCHORS.get(_t) or ())
        keep_types = set(spec["node_types"]) | anchor_kinds | {"System", "Container", "Component", "Module"}
        emit("status", f"aspect `{aspect}`: {len(scopes)} scope(s)")
        added_nodes = added_edges = 0
        for scope_node in scopes:
            if session is not None and hasattr(session, "reset_keep_base"):
                session.reset_keep_base()   # R11: bound the conversation per pass
            if scope_node is None:
                summary, scope_id = graph_summary(graph, aspect, ASPECTS), None
            else:
                summary = scope_mod.scope_summary(graph, scope_node["id"], max_chars=scope_chars,
                                                  keep_types=keep_types)
                scope_id = scope_node["id"]
            prompt = build_aspect_prompt(repo_path.name, aspect, spec["node_types"],
                                         spec.get("edge_types") or [], anchors,
                                         summary, max_repairs, relevant_sources=relevant,
                                         retrieval=bool(llm.get("retrieval")), scope=scope_id)
            try:
                candidate, _meta = _run_pass(
                    agent, f"aspect:{aspect}", repo_path.name, code_files,
                    _constraints(ctx_cfg, len(code_files)), max_repairs, None, llm, runner, cfg, run, emit,
                    prompt=prompt, session=session,
                )
            except Exception as exc:  # noqa: BLE001 - a failed aspect must not kill the run
                emit("error", f"aspect pass `{aspect}` failed: {exc}")
                continue
            merged, report = enforce_aspect(graph, candidate, aspect, ASPECTS, max_nodes=max_nodes)
            merged, validation = _salvage_aspect(merged, aspect, emit)
            if not validation["ok"]:
                emit("error", f"aspect pass `{aspect}` rejected (invalid graph): "
                              + "; ".join(validation["errors"][:4]))
                continue
            graph = merged
            added_nodes += len(report["added_nodes"])
            added_edges += len(report["added_edges"])
            if report["skipped"]:
                emit("error", f"aspect `{aspect}` skipped {len(report['skipped'])} element(s): "
                              + "; ".join(report["skipped"][:4]))
            if report.get("capped"):
                emit("error", f"aspect `{aspect}`: {len(report['capped'])} element(s) dropped by the "
                              f"growth cap ({max_nodes})")
        emit("status", f"aspect `{aspect}`: +{added_nodes} nodes, +{added_edges} edges")
    return graph


def _salvage_aspect(graph: dict, aspect: str, emit) -> tuple[dict, dict]:
    """R35: don't discard a whole aspect pass over a few bad edges.

    A weaker model typically gets the aspect's **nodes** right but draws some
    `implements`/`realizes`/anchor edges to the wrong endpoint kind. Dropping only the
    offending edges keeps the nodes (so aspects accumulate) while keeping the graph valid.
    Loops because removing one edge can surface the next error.
    """
    from .graph_schema import validate_graph

    dropped = 0
    validation = validate_graph(graph)
    for _ in range(12):
        if validation["ok"]:
            break
        bad: set[tuple[str, str]] = set()
        errors = validation["errors"]
        for edge in graph.get("edges") or []:
            pair = f'{edge.get("source")}->{edge.get("target")}'
            if any(pair in err for err in errors):
                bad.add((str(edge.get("source")), str(edge.get("target"))))
        if not bad:
            break
        before = len(graph.get("edges") or [])
        graph["edges"] = [e for e in (graph.get("edges") or [])
                          if (str(e.get("source")), str(e.get("target"))) not in bad]
        removed = before - len(graph["edges"])
        if not removed:
            break
        dropped += removed
        validation = validate_graph(graph)
    if dropped:
        emit("error", f"aspect `{aspect}`: dropped {dropped} invalid edge(s) to keep the pass")
    return graph, validation


def _run_reconcile_fix(session, graph: dict, emit) -> dict:
    """Ф3.9: ask the agent to fill missing evidence/relationships, merge safely."""
    from .aspect_pass import apply_correction, find_gaps, reconcile_subgraph
    from .graph_schema import validate_graph
    from .prompt import build_reconcile_prompt

    gaps = find_gaps(graph)
    if not gaps["no_evidence"] and not gaps["no_edges"]:
        return graph
    if session is None:
        emit("status", "reconciliation fix: no agent session available (CLI agent), report only")
        return graph
    emit("status", f"reconciliation fix: {len(gaps['no_evidence'])} element(s) without evidence, "
                   f"{len(gaps['no_edges'])} without relationships — asking the agent")
    sub = reconcile_subgraph(graph, gaps)          # R38: bounded subgraph, not the whole graph
    emit("status", f"reconciliation fix: bounded subgraph with {len(sub['nodes'])} node(s) "
                   f"(of {len(graph.get('nodes') or [])})")
    try:
        candidate = session.ask(build_reconcile_prompt(sub, gaps), {})
    except Exception as exc:  # noqa: BLE001 - a failed fix must not kill the run
        emit("error", f"reconciliation fix failed: {exc}")
        return graph
    fixed, report = apply_correction(graph, candidate)
    validation = validate_graph(fixed)
    if not validation["ok"]:
        emit("error", "reconciliation fix rejected (invalid graph): "
                      + "; ".join(validation["errors"][:4]))
        return graph
    if report["filled"] or report["added_edges"]:
        emit("status", f"reconciliation fix: +{len(report['filled'])} evidence, "
                       f"+{len(report['added_edges'])} relationship(s) (validated)")
    if report["ignored_nodes"]:
        emit("error", f"reconciliation fix: {len(report['ignored_nodes'])} new node(s) ignored "
                      "(corrections cannot add elements)")
    if report["ignored_edges"]:
        emit("error", f"reconciliation fix: {len(report['ignored_edges'])} relationship(s) ignored")
    return fixed


def _report_reconciliation(graph: dict, emit) -> None:
    """Ф3.9: point out elements that ended a run without relationships/evidence.

    Плюс отчёт о покрытии: неполнота по уровням C4 и аспектам должна быть видна в
    ленте прогона, а не обнаруживаться на глаз по картинке.
    """
    from .evaluate import aspect_metrics

    try:
        from . import merge as merge_mod
        cov = merge_mod.coverage_report(graph)
        emit("status", "coverage: levels " +
             ", ".join(f"{k} {v}" for k, v in cov["levels"].items()) +
             " · aspects " + ", ".join(f"{k} {v}" for k, v in sorted(cov["aspects"].items())))
        if cov["missing_levels"] or cov["missing_aspects"]:
            missing = []
            if cov["missing_levels"]:
                missing.append("levels " + ", ".join(cov["missing_levels"]))
            if cov["missing_aspects"]:
                missing.append("aspects " + ", ".join(cov["missing_aspects"]))
            emit("error", "coverage: missing " + " · ".join(missing))
    except Exception as exc:  # noqa: BLE001 - отчёт не должен ломать прогон
        emit("log", f"coverage report failed: {exc}")

    metrics = aspect_metrics(graph)
    orphans = sum(m["orphans"] for m in metrics.values())
    no_evidence = sum(m["without_evidence"] for m in metrics.values())
    # R11/A3.2: a deterministic coverage-driven plan (what to reconstruct next)
    steps = merge_mod.next_steps(graph)
    if steps:
        emit("status", "next steps: " + " · ".join(steps[:5]))
    if not orphans and not no_evidence:
        emit("status", "reconciliation: every element has a relationship and evidence")
        return
    worst = sorted(((a, m["orphans"], m["without_evidence"]) for a, m in metrics.items()
                    if m["orphans"] or m["without_evidence"]),
                   key=lambda item: -(item[1] + item[2]))[:3]
    sample = "; ".join(f"`{a}`: {o} orphan(s), {e} without evidence" for a, o, e in worst)
    emit("error", f"reconciliation: {orphans} element(s) without relationships, "
                  f"{no_evidence} without evidence — {sample}")


def _prepare(files, ctx_cfg: dict):
    base = _constraints(ctx_cfg, 0)
    return compress(files, base["max_chars"], base["compress_at"], base["strategy"])


def _run_pass(agent, source, repo_name, files, constraints, max_repairs, output_path, llm, runner, cfg, run, emit,
              prompt=None, session=None, include_files=False):
    prompt = prompt or build_prompt(repo_name, constraints, output_path, max_repairs, source)
    if session is not None:
        # one agent session for the whole run: ask it instead of starting a new
        # one (Ф3.10); `include_files` marks the request that carries the sources
        emit("status", f"{source}: request sent to the agent session")
        graph = session.ask(prompt, constraints, include_files=include_files)
        emit("status", f"{source}: graph received from the agent session")
        return graph, {"container": session.name, "session": session.session_id, "limits": session.limits}
    # no session: CLI agents run as a one-shot sandbox job
    return _run_docker(agent, prompt, constraints, repo_name, files, cfg, run, emit)


def _mirror_session_flags(cfg: dict, llm: dict) -> None:
    """Mirror the session-relevant flags from ``llm`` onto ``cfg['llm']``.

    ``LocalSession``/``DockerSession`` rebuild their own ``llm`` from ``cfg`` (see
    ``_open_session``), so a flag set only on the runner-side ``llm`` would be
    silently ignored by the session. Copy the flags that select its behaviour.
    """
    cfg.setdefault("llm", {})
    cfg["llm"]["allowed_tools"] = llm["allowed_tools"]
    cfg["llm"]["retrieval"] = llm["retrieval"]


def reconstruct(repo: str, agent_id: str, cfg: dict, run=None, options: dict | None = None) -> tuple[dict, dict]:
    raw_emit = run.add_event if run else (lambda *_a: None)
    metrics_holder = {"text": None}

    def emit(kind, text):  # noqa: ANN001 - captures the agent metrics line into meta
        if kind == "status" and isinstance(text, str) and text.startswith("metrics:"):
            metrics_holder["text"] = text
        raw_emit(kind, text)

    emit("status", f"run started for `{repo}`")

    agent = agents.get_agent(agent_id)
    if not agent:
        raise ValueError(f"unknown agent: {agent_id}")

    session: DockerSession | None = None
    emit("status", "resolving repository (cloning if it is a URL)…")
    repo_path, tmp = resolve_repo(repo)
    try:
        emit("status", f"repository ready: {repo_path.name}")
        ctx_cfg = dict(cfg.get("context", {}) or {})
        is_remote = tmp is not None
        trust_ignore, trust_reason = _trust_ignore(is_remote, ctx_cfg, repo_path)
        if is_remote and not trust_ignore:
            emit("status", f"remote repository: its own ignore files are not trusted ({trust_reason})")
        options = options or {}
        if options.get("aspect_list") is not None and "aspect_list" in options:
            # an explicit empty list means "base pass only" (fast acceptance runs)
            ctx_cfg["aspect_list"] = list(options["aspect_list"] or [])
        agent_cfg = cfg.get("agent", {}) or {}
        max_repairs = int(agent_cfg.get("max_repairs", 3))
        compare_docs = bool(ctx_cfg.get("compare_docs", True))
        runner = agent_cfg.get("runner", "docker")
        output_path = CLI_OUTPUT if agent["kind"] == "cli" else None

        llm = dict(cfg.get("llm", {}))
        llm["max_repairs"] = max_repairs
        # R11/A4: the agent mode selects the allowed tool set (default: all)
        mode = str((options or {}).get("mode") or "reconstruct")
        llm["allowed_tools"] = mode_tools(mode)
        # R11/A7: retrieval-first — send a repo map and let the agent read on demand
        llm["retrieval"] = bool(ctx_cfg.get("agent_retrieval"))
        _mirror_session_flags(cfg, llm)
        emit("status", f"agent mode: {mode}")

        # ---- pass 1: reconstruct from source code (or design from documents)
        emit("status", "collecting source files…")
        recent = recent_files(repo_path)            # G1/ADR-0027: changed files get priority
        if recent:
            emit("status", f"git: {len(recent)} recently-changed file(s) prioritised")
        raw_code_files = collect_files(repo_path, include_docs=False, recent=recent,
                                       trust_ignore=trust_ignore)
        design_mode = False
        if not raw_code_files and ctx_cfg.get("design_from_docs", True):
            design_docs = collect_files(repo_path, docs_only=True, trust_ignore=trust_ignore)
            if design_docs:
                design_mode = True
                raw_code_files = design_docs
                emit("status", f"no source code: designing the architecture from "
                               f"{len(design_docs)} document(s)")
        if not raw_code_files:
            raise RuntimeError("no readable source files or documents found in the repository")
        raw_code_files, proc_report = processors.apply(raw_code_files, ctx_cfg.get("processors") or [])
        budget_meta = _budget_meta(raw_code_files, ctx_cfg, emit)
        if not design_mode:
            emit("status", f"collected {len(raw_code_files)} source files; compressing context…")
        code_files, code_report = _prepare(raw_code_files, ctx_cfg)
        code_report.update(budget_meta)
        code_report["recent_files"] = len(recent)
        code_report["processors"] = proc_report.get("processed", [])
        emit(
            "status",
            f"pass 1/2 - {'design from documents' if design_mode else 'source code'}: "
            f"{code_report['files_out']} files, "
            f"{code_report['original_chars']}->{code_report['final_chars']} chars",
        )
        # R11/A1.3: a deterministic structural floor from the repository, used as
        # the base graph if the agent returns nothing (and as a prior for live runs).
        seed_graph = None
        if not design_mode:
            seed_graph = seed_structure(raw_code_files, prefix=repo_path.name)
            emit("status", f"seed: {len(seed_graph['nodes'])} structural element(s) from the repository")
        if runner != "docker" and agent["kind"] != "builtin":
            raise ValueError(f"agent `{agent['id']}` requires the docker runner")
        # one agent session per material set (Ф3.10): the sources go once, every
        # later pass is a short message in the same conversation
        session = _open_session(agent, repo_path.name, code_files, cfg, run, emit, runner)

        # Ф3.7: resume — start from a saved model instead of reconstructing the base
        graph = None
        meta: dict = {}
        resume_model = str(options.get("model") or "").strip()
        if resume_model and resume_model != "repo":
            from . import model_store
            graph = model_store.load_model(config_mod.MODELS_DIR, resume_model)
            if graph is None:
                raise ValueError(f"unknown model to resume from: {resume_model}")
            emit("status", f"resuming from the saved model `{resume_model}`: "
                           f"{len(graph.get('nodes') or [])} nodes, base pass skipped")
            meta = {"resumed_from": resume_model}
        resumed = graph is not None

        if not resumed:
            base_prompt = build_design_prompt(repo_path.name, _constraints(ctx_cfg, len(code_files)),
                                          max_repairs) if design_mode else None
            graph, meta = _run_pass(
                agent, "code", repo_path.name, code_files, _constraints(ctx_cfg, len(code_files)),
                max_repairs, output_path, llm, runner, cfg, run, emit, session=session, include_files=True,
                prompt=base_prompt,
            )
            if seed_graph is not None and not (graph.get("nodes") or []):
                graph = seed_graph
                emit("status", "base pass returned no elements — the seeded structure is used as the floor")
            elif seed_graph is not None:
                graph, _seed_kept = _merge_seed_floor(graph, seed_graph)
                if _seed_kept:
                    emit("status", f"kept {_seed_kept} Container(s) from the deterministic seed floor")

        if not resumed and ctx_cfg.get("extract_aspects", True):
            from .extract import augment_graph
            # Extraction runs on the full collected sources (not the compressed
            # context) so a tight context budget cannot drop aspect elements.
            graph, extract_report = augment_graph(graph, raw_code_files)
            emit("status", f"aspect-aware extraction: {len(graph['nodes'])} nodes")
            dropped = extract_report.get("dropped") or []
            if dropped:
                sample = ", ".join(f"{d['type']}({d['name']})" for d in dropped[:5])
                emit("error", f"aspect extraction skipped {len(dropped)} element(s) with no valid "
                              f"anchor: {sample}")

        # ---- pass 1b: sequential, agent-verified aspect reconstruction (Ф3.5)
        if ctx_cfg.get("aspect_passes", True) and llm.get("mode") != "mock":
            graph = _run_aspect_passes(agent, repo_path, code_files, graph, ctx_cfg, llm, runner,
                                       cfg, run, emit, max_repairs, output_path, session=session)

        # ---- Ф3.9: reconciliation — let the agent fill gaps, then report
        if ctx_cfg.get("reconcile_fix", True):
            if session is not None and hasattr(session, "reset_keep_base"):
                session.reset_keep_base()   # R11: bounded conversation
            graph = _run_reconcile_fix(session, graph, emit)

        # ---- R11/A3.3: coverage loop — collect the aspects still missing (opt-in)
        if ctx_cfg.get("coverage_loop") and llm.get("mode") != "mock":
            attempted = list(ctx_cfg.get("aspect_list") or [])
            for _ in range(max(1, int(ctx_cfg.get("coverage_rounds", 1) or 1))):
                targets = coverage_targets(graph, attempted, 0)
                if not targets:
                    break
                emit("status", "coverage loop: " + ", ".join(targets))
                loop_cfg = dict(ctx_cfg)
                loop_cfg["aspect_list"] = targets
                graph = _run_aspect_passes(agent, repo_path, code_files, graph, loop_cfg, llm, runner,
                                           cfg, run, emit, max_repairs, output_path, session=session)
                attempted.extend(targets)
        if ctx_cfg.get("reconcile_report", True):
            _report_reconciliation(graph, emit)

        # ---- pass 2: reconstruct from documentation and compare
        meta["docs_pass"] = False
        if design_mode:
            emit("status", "design mode: the documentation already shaped the base pass; "
                           "skipping the comparison pass")
            compare_docs = False
        if compare_docs:
            emit("status", "collecting documentation…")
            docs_files = collect_files(repo_path, docs_only=True, trust_ignore=trust_ignore)
            if docs_files:
                docs_files, _ = processors.apply(docs_files, ctx_cfg.get("processors") or [])
                _budget_meta(docs_files, ctx_cfg, emit)
                docs_files, docs_report = _prepare(docs_files, ctx_cfg)
                emit(
                    "status",
                    f"pass 2/2 - documentation: {docs_report['files_out']} files; comparing",
                )
                # the docs pass uses a different material set, so it gets its
                # own session (one container / conversation for that pass)
                docs_session = _open_session(agent, repo_path.name, docs_files, cfg, run, emit, runner)
                try:
                    docs_graph, _ = _run_pass(
                        agent, "docs", repo_path.name, docs_files, _constraints(ctx_cfg, len(docs_files)),
                        max_repairs, output_path, llm, runner, cfg, run, emit,
                        session=docs_session, include_files=True,
                    )
                finally:
                    if docs_session is not None:
                        try:
                            docs_session.close()
                        except Exception:  # noqa: BLE001 - closing is best-effort
                            pass
                graph = merge_graphs(graph, docs_graph)
                deviations = sum(1 for n in graph["nodes"] if n.get("deviation"))
                emit(
                    "status",
                    f"merged code + docs: {len(graph['nodes'])} nodes, {len(graph['edges'])} edges, "
                    f"{deviations} node deviation(s) flagged",
                )
                meta["docs_pass"] = True
            else:
                emit("status", "no documentation found; comparison skipped")

        # R11/A2.5 (ADR-0023): relationships between services must be **trustworthy** —
        # corroborated by standard deployment artifacts. Drop any inter-container
        # depends_on/calls edge the LLM fabricated that no artifact supports.
        try:
            from .relations import service_edges as _rel_edges
            trusted = [(frozenset(_name_tokens(a)), frozenset(_name_tokens(b)))
                       for a, b, *_ in _rel_edges(code_files)]
        except Exception:  # noqa: BLE001 - relations are best-effort
            trusted = []
        nname = {n.get("id"): n.get("name") for n in graph.get("nodes") or []}
        nobj = {n.get("id"): n for n in graph.get("nodes") or []}

        def _container_of(nid):
            seen: set = set()
            c = nobj.get(nid)
            while c is not None:
                if c.get("type") == "Container":
                    return c["id"]
                p = c.get("parent")
                if not p or p in seen:
                    return None
                seen.add(p)
                c = nobj.get(p)
            return None

        def _trustworthy(e: dict) -> bool:
            if e.get("type") not in ("depends_on", "calls"):
                return True
            a, b = _container_of(e.get("source")), _container_of(e.get("target"))
            if not a or not b or a == b:              # not an inter-service edge
                return True
            ts, tt = frozenset(_name_tokens(nname.get(a))), frozenset(_name_tokens(nname.get(b)))
            return any(ts and tt and (ts <= x or x <= ts) and (tt <= y or y <= tt) for x, y in trusted)

        _before = len(graph.get("edges") or [])
        graph["edges"] = [e for e in graph.get("edges") or [] if _trustworthy(e)]
        if len(graph["edges"]) != _before:
            emit("status", f"relationships: dropped {_before - len(graph['edges'])} "
                           f"uncorroborated service edge(s); kept {len(graph['edges'])}")

        meta.update({
            "runner": runner,
            "agent": agent_id,
            "repo_path": str(repo_path),
            "files": len(code_files),
            "context": code_report,
            "coverage": coverage_report(graph),
            "coverage_next_steps": next_steps(graph),
            "metrics": metrics_holder["text"],
        })
        return graph, meta
    finally:
        if session is not None:
            try:
                session.close()
            except Exception:  # noqa: BLE001 - closing is best-effort
                pass
        if tmp is not None:
            tmp.cleanup()


def _image(agent: dict, cfg: dict) -> str:
    overrides = (cfg.get("agent", {}) or {}).get("images", {}) or {}
    return overrides.get(agent["id"]) or agent["image"]


def _limit_args(limits: dict) -> list[list[str]]:
    """Translate sandbox limits into `docker run` flags (Ф1.2)."""
    args: list[list[str]] = []
    if limits.get("memory"):
        args.append(["--memory", str(limits["memory"])])
    if limits.get("cpus"):
        args.append(["--cpus", str(limits["cpus"])])
    if limits.get("pids"):
        args.append(["--pids-limit", str(int(limits["pids"]))])
    if limits.get("read_only"):
        args.append(["--read-only"])
        args.append(["--tmpfs", "/tmp"])
    if limits.get("cap_drop_all"):
        args.append(["--cap-drop", "ALL"])
    if limits.get("no_new_privileges"):
        args.append(["--security-opt", "no-new-privileges"])
    return args


class LocalSession:
    """In-process continuous conversation for one run (Ф3.10).

    The collected sources are sent once; every later pass is a short message in
    the same conversation, so nothing is re-sent per pass.
    """

    def __init__(self, agent, repo_name, files, cfg, run, emit):
        if agent["kind"] != "builtin":
            raise ValueError(f"agent `{agent['id']}` cannot run in-process")
        if str(BASE) not in sys.path:
            sys.path.insert(0, str(BASE))
        from agent.core import Session as CoreSession

        self.agent, self.name = agent, "local"
        self.session_id = uuid.uuid4().hex[:12]
        self.limits: dict = {}
        self.run = run
        llm = dict(cfg.get("llm", {}))
        llm["max_repairs"] = int((cfg.get("agent", {}) or {}).get("max_repairs", 3))
        validate_url = _local_validate_url()
        if validate_url and not llm.get("validate_url"):
            llm["validate_url"] = validate_url
        emit("status", "opening the in-process agent session (one conversation for the whole run)")
        self._session = CoreSession(repo_name, files, llm, on_event=emit)

    def ask(self, prompt, constraints, include_files=False) -> dict:
        return self._session.ask(prompt, include_files=include_files)

    def close(self) -> None:
        self._session = None


def _open_session(agent, repo_name, files, cfg, run, emit, runner):
    """Open one agent session per material set; CLI agents use the sandbox job."""
    if agent["kind"] != "builtin":
        return None
    if runner == "docker":
        return DockerSession(agent, repo_name, files, cfg, run, emit)
    return LocalSession(agent, repo_name, files, cfg, run, emit)


class DockerSession:
    """One sandbox container serving every request of a run (Ф3.10).

    The repository snapshot is uploaded once (``sandbox.create_session``) and the
    container is started once; the base pass, every aspect pass and the docs pass
    are then queued into the same session, so nothing is re-created or re-uploaded
    per pass. ``close()`` ends the session and removes the container.
    """

    def __init__(self, agent, repo_name, files, cfg, run, emit):
        if not runtime.PUBLIC_BASE:
            raise RuntimeError("server public base URL is not set; start via server.py")
        self.agent, self.cfg, self.run, self.emit = agent, cfg, run, emit
        self.llm = dict(cfg.get("llm", {}) or {})
        self.emit = emit
        gateway.ensure_token(cfg)
        self.lease = gateway.issue_lease(cfg, agent["id"])["token"]
        self.session_id, self.token = sandbox.create_session(
            files, repo_name, agent["id"], on_event=(run.add_event if run else None))

        agent_cfg = cfg.get("agent", {}) or {}
        base = runtime.PUBLIC_BASE.rstrip("/")
        image = _image(agent, cfg)
        volume = agent_cfg.get("volume", "archide-agent-data")
        volume_mount = agent_cfg.get("volume_mount", "/agent-data")
        volume_enabled = agent_cfg.get("volume_enabled", True)
        env = {
            "ARCHIDE_SANDBOX_BASE": base,
            "ARCHIDE_SESSION_ID": self.session_id,
            "ARCHIDE_SESSION_TOKEN": self.token,
            "ARCHIDE_DATA": volume_mount,
            "ARCHIDE_AGENT_DIR": f"{volume_mount}/{agent['id']}",
            "ARCHIDE_SHARED_DIR": f"{volume_mount}/shared",
            "ARCHIDE_SCRATCH_DIR": f"{volume_mount}/scratch/{self.session_id}",
            "ARCHIDE_MAX_REPAIRS": str(agent_cfg.get("max_repairs", 3)),
            "ARCHIDE_MAX_CONTEXT": str(self.llm.get("max_context_chars", 0)),
            "ARCHIDE_VALIDATE_URL": f"{base}/api/validate",
            "ARCHIDE_GRAPH_URL": f"{base}/api/graph/apply",
            "LLM_BASE_URL": f"{base}/llm/v1",
            "LLM_API_KEY": self.lease,
            "LLM_MODEL": str(self.llm.get("model", "")),
            "LLM_MODE": str(self.llm.get("mode", "live")),
            "LLM_TIMEOUT": str(self.llm.get("timeout", 180)),
            "KILO_PROVIDER": "archide",
            "KILO_MODEL": f"archide/{self.llm.get('model', '')}",
        }
        limits = dict(agent_cfg.get("limits", {}) or {})
        limits.update(agent.get("limits", {}) or {})
        self.limits = limits

        name = "archide-sbx-" + uuid.uuid4().hex[:12]
        self.name = name
        cmd = ["docker", "run", "-d", "--name", name,
               "--add-host", "host.docker.internal:host-gateway"]
        for flag in _limit_args(limits):
            cmd += flag
        if volume_enabled and volume:
            subprocess.run(["docker", "volume", "create", volume], capture_output=True, text=True)
            cmd += ["-v", f"{volume}:{volume_mount}"]
        for key, value in env.items():
            cmd += ["-e", f"{key}={value}"]
        cmd.append(image)
        emit("status", f"starting the agent session (one container for the whole run) image `{image}`")
        started = subprocess.run(cmd, capture_output=True, text=True)
        if started.returncode != 0:
            raise RuntimeError(
                f"docker run failed (exit {started.returncode}):\n{started.stderr.strip()[-1500:]}\n"
                f"Hint: build the image with `docker build -t {image} "
                f"{'agents/kilo' if agent['kind'] == 'cli' else 'agent'}/`."
            )
        if run:
            run.container = name
        self.last_log = 0
        emit("log", f"container {name} started (session {self.session_id})")

    def _stream_logs(self, full: bool = False) -> str:
        logs = _container_logs(self.name)
        if not full and len(logs) > self.last_log:
            self.emit("log", logs[self.last_log:])
        self.last_log = len(logs)
        return logs

    def ask(self, prompt, constraints, include_files: bool = False) -> dict:
        # `include_files` is a local-session concern: the container already holds
        # the repository snapshot uploaded when the session was opened.
        request_id = sandbox.session_submit(self.session_id, prompt, constraints)
        if request_id is None:
            raise RuntimeError("the agent session is closed")
        deadline = time.time() + float(self.llm.get("timeout", 180)) + 120
        while True:
            if self.run and self.run.cancel.is_set():
                raise CancelledError()
            graph, error = sandbox.session_wait(self.session_id, request_id, 5.0)
            if error:
                raise RuntimeError(f"agent failed: {error}\n{self._stream_logs(full=True)[-1500:]}")
            if graph:
                self._stream_logs()
                return graph
            self._stream_logs()
            if time.time() > deadline:
                raise RuntimeError("agent timed out\n" + self._stream_logs(full=True)[-1500:])

    def close(self) -> None:
        try:
            sandbox.session_close(self.session_id, self.token)
        finally:
            try:
                self._stream_logs()
            finally:
                subprocess.run(["docker", "rm", "-f", self.name], capture_output=True, text=True)


def _run_docker(agent, prompt, constraints, repo_name, files, cfg, run, emit) -> tuple[dict, dict]:
    if not runtime.PUBLIC_BASE:
        raise RuntimeError("server public base URL is not set; start via server.py")

    gateway.ensure_token(cfg)  # master token exists
    gw_token = gateway.issue_lease(cfg, agent["id"])["token"]  # container gets a lease
    llm = cfg.get("llm", {})
    job_id, job_token = sandbox.create_job(
        files, prompt, constraints, repo_name, agent["id"],
        on_event=(run.add_event if run else None),
    )

    agent_cfg = cfg.get("agent", {}) or {}
    base = runtime.PUBLIC_BASE.rstrip("/")
    image = _image(agent, cfg)
    volume = agent_cfg.get("volume", "archide-agent-data")
    volume_mount = agent_cfg.get("volume_mount", "/agent-data")
    volume_enabled = agent_cfg.get("volume_enabled", True)

    env = {
        "ARCHIDE_SANDBOX_BASE": base,
        "ARCHIDE_JOB_ID": job_id,
        "ARCHIDE_JOB_TOKEN": job_token,
        "ARCHIDE_OUTPUT": CLI_OUTPUT,
        "ARCHIDE_DATA": volume_mount,
        "ARCHIDE_AGENT_DIR": f"{volume_mount}/{agent['id']}",
        "ARCHIDE_SHARED_DIR": f"{volume_mount}/shared",
        "ARCHIDE_SCRATCH_DIR": f"{volume_mount}/scratch/{job_id}",
        "ARCHIDE_MAX_REPAIRS": str(agent_cfg.get("max_repairs", 3)),
        "ARCHIDE_VALIDATE_URL": f"{base}/sandbox/validate/{job_id}?token={job_token}",
        "LLM_BASE_URL": f"{base}/llm/v1",
        "LLM_API_KEY": gw_token,
        "LLM_MODEL": str(llm.get("model", "")),
        "LLM_MODE": str(llm.get("mode", "live")),
        "LLM_TIMEOUT": str(llm.get("timeout", 180)),
        "KILO_PROVIDER": "archide",
        "KILO_MODEL": f"archide/{llm.get('model', '')}",
    }

    limits = dict(agent_cfg.get("limits", {}) or {})
    limits.update(agent.get("limits", {}) or {})

    name = "archide-sbx-" + uuid.uuid4().hex[:12]
    cmd = ["docker", "run", "-d", "--name", name,
           "--add-host", "host.docker.internal:host-gateway"]
    for flag in _limit_args(limits):
        cmd += flag
    if volume_enabled and volume:
        # a named volume: shared by all agents, no host file-sharing needed
        subprocess.run(["docker", "volume", "create", volume], capture_output=True, text=True)
        cmd += ["-v", f"{volume}:{volume_mount}"]
    for key, value in env.items():
        cmd += ["-e", f"{key}={value}"]
    cmd.append(image)

    mount_note = f" (shared volume `{volume}` -> {volume_mount})" if (volume_enabled and volume) else ""
    emit("status", f"starting sandbox image `{image}`{mount_note}")
    started = subprocess.run(cmd, capture_output=True, text=True)
    if started.returncode != 0:
        raise RuntimeError(
            f"docker run failed (exit {started.returncode}):\n{started.stderr.strip()[-1500:]}\n"
            f"Hint: build the image with `docker build -t {image} "
            f"{'agents/kilo' if agent['kind'] == 'cli' else 'agent'}/`."
        )
    if run:
        run.container = name
    emit("log", f"container {name} started")

    deadline = time.time() + float(llm.get("timeout", 180)) + 120
    last_log = 0
    try:
        while True:
            if run and run.cancel.is_set():
                raise CancelledError()
            if sandbox.is_done(job_id):
                break
            if time.time() > deadline:
                raise RuntimeError("agent timed out")
            logs = _container_logs(name)
            if len(logs) > last_log:
                emit("log", logs[last_log:])
                last_log = len(logs)
            time.sleep(1.0)

        logs = _container_logs(name)
        if len(logs) > last_log:
            emit("log", logs[last_log:])
        graph, error = sandbox.get_outcome(job_id)
        if error:
            raise RuntimeError(f"agent failed: {error}\n{logs[-1500:]}")
        if not graph:
            raise RuntimeError(f"agent returned no graph\n{logs[-1500:]}")
        emit("status", "graph received from the agent")
        return graph, {"container": name, "job": job_id, "limits": limits}
    finally:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True, text=True)


def _container_logs(name: str) -> str:
    out = subprocess.run(["docker", "logs", name], capture_output=True, text=True)
    return (out.stdout or "") + (out.stderr or "")
