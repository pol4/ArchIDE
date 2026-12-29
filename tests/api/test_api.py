#!/usr/bin/env python3
"""ArchIDE API-level e2e tests (Python stdlib only).

Runs against a server started by tests/run_e2e.sh. Covers scenarios S1-S3, S5-S9.
"""
from __future__ import annotations

import http.server
import json
import os
import pathlib
import shutil
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

BASE = os.environ.get("ARCHIDE_TEST_URL", "http://127.0.0.1:8901")
ROOT = pathlib.Path(__file__).resolve().parents[2]
POC = ROOT / "archide-poc"
REPO = str(ROOT / "tests" / "fixtures" / "sample_repo")
DATA = os.environ.get("ARCHIDE_DATA", "")
STUB_STATE = os.environ.get("STUB_STATE", "")

_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
RESULTS: list[tuple[str, bool, str]] = []


def req(method: str, path: str, body=None, headers=None, timeout: float = 40):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(BASE + path, data=data, method=method)
    request.add_header("Content-Type", "application/json")
    for key, value in (headers or {}).items():
        request.add_header(key, value)
    try:
        with _opener.open(request, timeout=timeout) as resp:
            raw = resp.read()
            return resp.status, json.loads(raw or b"{}")
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            return exc.code, json.loads(raw or b"{}")
        except json.JSONDecodeError:
            return exc.code, {"raw": raw.decode("utf-8", "ignore")}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Return 3xx as-is so a test can inspect Location/Set-Cookie."""

    def redirect_request(self, *args, **kwargs):
        return None


def req_cookies(method: str, path: str, body=None, headers=None, cookies=None, timeout: float = 20):
    """Request without following redirects; returns (status, headers, cookies, body)."""
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(BASE + path, data=data, method=method)
    request.add_header("Content-Type", "application/json")
    if cookies:
        request.add_header("Cookie", "; ".join(f"{k}={v}" for k, v in cookies.items()))
    for key, value in (headers or {}).items():
        request.add_header(key, value)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect)
    try:
        with opener.open(request, timeout=timeout) as resp:
            status, hdrs, raw = resp.status, resp.headers, resp.read()
    except urllib.error.HTTPError as exc:
        status, hdrs, raw = exc.code, exc.headers, exc.read()
    jar = {}
    for value in (hdrs.get_all("Set-Cookie") or []):
        head = value.split(";")[0]
        if "=" in head:
            key, val = head.split("=", 1)
            jar[key.strip()] = val.strip()
    return status, hdrs, jar, raw


def check(name: str, cond: bool, detail: str = "") -> None:
    RESULTS.append((name, bool(cond), detail))
    print(("PASS  " if cond else "FAIL  ") + name + (("  :: " + detail) if (detail and not cond) else ""))


def put_config(patch: dict) -> None:
    req("PUT", "/api/config", patch)


def run_and_wait(repo: str, agent: str, timeout: float = 60, options: dict | None = None) -> tuple[dict, list]:
    body = {"repo": repo, "agent": agent}
    body.update(options or {})
    status, resp = req("POST", "/api/reconstruct", body)
    run_id = resp.get("run_id")
    if not run_id:
        raise RuntimeError(f"no run_id: {status} {resp}")
    since, events = 0, []
    deadline = time.time() + timeout
    while time.time() < deadline:
        _, snap = req("GET", f"/api/runs/{run_id}?since={since}")
        events += snap.get("events", [])
        since = snap.get("event_count", since)
        if snap.get("status") != "running":
            return snap, events
        time.sleep(0.4)
    raise RuntimeError("run timed out")


def main() -> int:
    print(f"API e2e against {BASE}  (repo={REPO})")
    sys.path.insert(0, str(POC))

    # S6 - agent registry
    _, agents = req("GET", "/api/agents")
    ids = [a.get("id") for a in agents.get("agents", [])]
    check("S6 agents registry lists builtin+kilocode", "builtin" in ids and "kilocode" in ids, str(ids))

    # S1 - config persistence
    put_config({"llm": {"mode": "mock", "model": "test-model"},
                "agent": {"runner": "local"},
                "context": {"compare_docs": False, "max_chars": 20000, "compress_at": 0.8, "strategy": "extract"}})
    _, cfg = req("GET", "/api/config")
    check("S1 config round-trip (GET == PUT)", cfg.get("llm", {}).get("mode") == "mock"
          and cfg.get("context", {}).get("compare_docs") is False)
    if DATA:
        p = pathlib.Path(DATA) / "config.json"
        on_disk = json.loads(p.read_text()) if p.exists() else {}
        check("S1 config persisted to disk", on_disk.get("llm", {}).get("mode") == "mock", str(p))

    # S2 - reconstruction from source code (single pass, mock/local)
    snap, events = run_and_wait(REPO, "builtin")
    val = snap.get("validation") or {}
    graph = snap.get("graph") or {}
    check("S2 run completes", snap.get("status") == "done", str(snap.get("status")))
    check("S2 graph valid and non-empty", bool(val.get("ok")) and len(graph.get("nodes", [])) > 0,
          json.dumps(val.get("errors", [])[:3]))
    check("S2 activity events present", any("pass 1/2" in e.get("text", "") for e in events))
    check("S2 the run emits a structural seed of the repository",
          any(e.get("text", "").startswith("seed:") for e in events),
          str([e.get("text") for e in events if e.get("text", "").startswith("seed:")][:1]))
    check("S2 the run plans the next coverage steps (deterministic)",
          any("next steps" in e.get("text", "") for e in events),
          str([e.get("text") for e in events if "next steps" in e.get("text", "")][:1]))
    check("S2 the run emits metrics (calls/steps/nodes)",
          any("metrics:" in e.get("text", "") for e in events),
          str([e.get("text") for e in events if "metrics:" in e.get("text", "")][:1]))
    check("S2 the run reports the agent mode",
          any(e.get("text", "").startswith("agent mode:") for e in events),
          str([e.get("text") for e in events if e.get("text", "").startswith("agent mode:")][:1]))
    check("R11/A6 the run meta carries coverage and agent metrics",
          isinstance(snap.get("meta", {}).get("coverage"), dict)
          and snap["meta"]["coverage"].get("levels") is not None
          and bool(snap["meta"].get("metrics")),
          str(sorted((snap.get("meta") or {}).keys())))

    # Ф2.1 - metamodel registry + model persistence
    _, mm = req("GET", "/api/metamodel")
    check("Ф2.1 metamodel registry exposed",
          bool(mm.get("node_types")) and bool(mm.get("edge_types")) and "structure" in (mm.get("aspects") or {}),
          str(list((mm.get("aspects") or {}).keys())))
    check("Ф2.1 referential actions exposed", "contains" in (mm.get("referential_actions") or {}))
    check("Ф2.1 run meta carries the model hash", bool((snap.get("meta") or {}).get("model_hash")))

    _, models = req("GET", "/api/models")
    names = [m.get("name") for m in models.get("models", [])]
    check("Ф2.1 model persisted after a run", len(names) > 0, str(names))
    if names:
        _, stored = req("GET", f"/api/models/{names[0]}")
        check("Ф2.1 stored model has nodes", bool(stored.get("nodes")))
        from backend import model_store  # noqa: E402
        check("Ф2.1 canonical hash is stable", model_store.model_hash(stored) == models["models"][0]["hash"])

    # Ф2.2 - aspect / anchor / cross-aspect validation
    check("Ф2.2 registry is self-consistent", mm.get("registry_errors") == [], str(mm.get("registry_errors")))
    aspect_nodes = [
        {"id": "sys://a", "type": "System", "parent": None, "evidence": ["a.py"]},
        {"id": "component://a/svc", "type": "Component", "parent": "sys://a", "evidence": ["svc.py"]},
        {"id": "iface://a/svc", "type": "Interface", "parent": "component://a/svc", "evidence": ["svc.py"]},
    ]
    st, r = req("POST", "/api/validate",
                {"graph": {"nodes": aspect_nodes, "edges": [{"source": "component://a/svc", "target": "iface://a/svc", "type": "exposes"}]}})
    check("Ф2.2 valid aspect graph accepted", st == 200 and r["validation"]["ok"] is True,
          str(r.get("validation", {}).get("errors")))

    st, r = req("POST", "/api/validate",
                {"graph": {"nodes": aspect_nodes, "edges": [{"source": "component://a/svc", "target": "component://a/svc", "type": "exposes"}]}})
    check("Ф2.2 cross-aspect violation rejected", r["validation"]["ok"] is False and any("exposes" in e for e in r["validation"]["errors"]),
          str(r["validation"]["errors"][:2]))

    st, r = req("POST", "/api/validate", {"graph": {"nodes": [
        {"id": "sys://a", "type": "System", "parent": None, "evidence": ["a.py"]},
        {"id": "actor://u", "type": "Actor", "parent": "sys://a", "evidence": ["a.py"]},
        {"id": "iface://x", "type": "Interface", "parent": "actor://u", "evidence": ["a.py"]},
    ], "edges": []}})
    check("Ф2.2 anchor violation rejected", r["validation"]["ok"] is False and any("anchored" in e for e in r["validation"]["errors"]),
          str(r["validation"]["errors"][:2]))

    st, _ = req("POST", "/api/validate", {"nope": 1})
    check("Ф2.2 validate rejects missing graph (400)", st == 400, str(st))

    # R11/A1 - ACI graph tools for the agent: incremental ops, coverage, view
    base_graph = {"nodes": aspect_nodes,
                  "edges": [{"source": "component://a/svc", "target": "iface://a/svc", "type": "exposes"}]}
    st, r = req("POST", "/api/graph/apply", {"graph": base_graph, "operations": [
        {"op": "add_node", "node": {"id": "data://a/order", "type": "DataEntity", "name": "Order",
                                    "parent": "component://a/svc", "evidence": ["order.py"]}}]})
    check("R11/A1 graph/apply adds a node via the gate",
          st == 200 and r.get("ok") and any(n["id"] == "data://a/order" for n in r["graph"]["nodes"])
          and r["validation"]["ok"] is True, f"{st} {str(r)[:140]}")

    st, r = req("POST", "/api/graph/apply", {"graph": base_graph, "operations": [
        {"op": "add_node", "node": {"id": "iface://bad", "type": "Interface", "name": "Bad",
                                    "parent": "data://missing", "evidence": ["x.py"]}}]})
    check("R11/A1 graph/apply reports validation errors for a bad op",
          st == 200 and r["validation"]["ok"] is False and len(r["validation"]["errors"]) >= 1,
          str(r.get("validation", {}).get("errors", [])[:2]))

    st, r = req("POST", "/api/graph/coverage", {"graph": base_graph})
    cov = r.get("coverage") or {}
    check("R11/A1 graph/coverage reports levels and aspects",
          st == 200 and isinstance(cov.get("levels"), dict) and isinstance(cov.get("aspects"), dict),
          str(r)[:160])
    check("R11/A3 graph/coverage plans the next steps (deterministic)",
          any("aspect" in s for s in (r.get("next_steps") or [])), str(r.get("next_steps"))[:160])

    from backend.merge import coverage_targets as _ct
    _targets = _ct(base_graph, ["data"], 2)
    check("R11/A3 coverage loop targets the missing aspects",
          isinstance(_targets, list) and len(_targets) == 2 and "data" not in _targets,
          str(_targets))

    req("PUT", "/api/models/planner", {"graph": {"nodes": [
        {"id": "system://p", "type": "System", "name": "p", "parent": None, "evidence": ["a.py"]},
        {"id": "container://p/c", "type": "Container", "name": "c", "parent": "system://p",
         "evidence": ["a.py"]}], "edges": []}})
    st_cm, cm = req("POST", "/api/models/planner/coverage-matrix", {})
    check("R11/A3 coverage-matrix surfaces the coverage plan",
          st_cm == 200 and isinstance(cm.get("next_steps"), list) and cm.get("next_steps"),
          str(cm)[:160])

    st, r = req("POST", "/api/graph/view", {"graph": base_graph, "scope": "component://a/svc", "depth": 1})
    check("R11/A1 graph/view returns a scope slice",
          st == 200 and (r.get("view") or {}).get("nodes"), str(r)[:120])

    st, r = req("POST", "/api/seed", {"name": "demo", "files": [
        {"path": "svc/package.json", "content": "{}"},
        {"path": "svc/src/api.js", "content": "import { q } from './db';\nexport function run() { return q(); }"},
        {"path": "svc/src/db.js", "content": "export function query() { return 1; }"},
    ]})
    g = r.get("graph") or {}
    seed_types = {n["type"] for n in g.get("nodes", [])}
    check("R11/A2 seed builds a C4 skeleton with evidence",
          st == 200 and {"System", "Container", "Component", "Module"} <= seed_types
          and all(n.get("evidence") for n in g["nodes"] if n["type"] in ("Container", "Component", "Module"))
          and r["validation"]["ok"] is True, f"{st} {str(r)[:160]}")

    check("R11/A2 seed derives depends_on edges from imports",
          any(e.get("type") == "depends_on" for e in g.get("edges", [])),
          str(g.get("edges"))[:160])

    st, r = req("POST", "/api/seed", {"name": "apiseed", "files": [
        {"path": "svc/package.json", "content": "{}"},
        {"path": "svc/src/api.py", "content": "from fastapi import FastAPI\napp=FastAPI()\n"
                                              "@app.get('/health')\ndef health(): return {}\n"},
    ]})
    ag = r.get("graph") or {}
    ops = [n for n in ag.get("nodes", []) if n.get("type") == "Operation"]
    check("R11/A2 seed derives interfaces/operations from routes",
          st == 200 and any(n.get("type") == "Interface" for n in ag.get("nodes", []))
          and any(n.get("name") == "GET /health" for n in ops)
          and any(e.get("type") == "exposes" for e in ag.get("edges", []))
          and r["validation"]["ok"] is True, f"{st} {str(ag)[:160]}")

    st, _ = req("POST", "/api/seed", {"nope": 1})
    check("R11/A2 seed rejects missing files (400)", st == 400, str(st))

    st, r = req("POST", "/api/seed", {"name": "k8sseed", "files": [
        {"path": "svc/main.py", "content": "print(1)\n"},
        {"path": "deploy/api.yaml", "content": "apiVersion: apps/v1\nkind: Deployment\nmetadata:\n  name: svc-api\n"},
        {"path": "deploy/worker.yaml", "content": "apiVersion: apps/v1\nkind: StatefulSet\nmetadata:\n  name: svc-worker\n"},
        {"path": "deploy/cron.yaml", "content": "apiVersion: batch/v1\nkind: CronJob\nmetadata:\n  name: nightly-job\n"},
        {"path": "deploy/multi.yaml", "content": "kind: Namespace\nmetadata:\n  name: ns\n---\nkind: CronJob\nmetadata:\n  name: multi-doc-job\n"},
        {"path": "deploy/notes.md", "content": "kind: Deployment\n  name: not-a-yaml\n"},
        {"path": "deploy/helm/templates/db.yaml", "content": "kind: Deployment\nmetadata:\n  name: {{ .Release.Name }}-db\n"},
        {"path": "deploy/gw.yaml", "content": "kind: HTTPRoute\nmetadata:\n  name: r\nspec:\n  rules:\n  - backendRefs: [{ name: admin-ui, port: 8080 }]\n"},
    ]})
    kg = r.get("graph") or {}
    knames = {n.get("name") for n in kg.get("nodes", []) if n.get("type") == "Container"}
    check("R11/A2 seed derives containers from Kubernetes workloads",
          st == 200 and {"svc-api", "svc-worker"} <= knames
          and "not-a-yaml" not in knames and "{{" not in knames
          and all(n.get("evidence") for n in kg.get("nodes", []) if n.get("type") == "Container")
          and r["validation"]["ok"] is True, f"{st} {sorted(knames)}")
    inames = {n.get("name") for n in kg.get("nodes", []) if n.get("type") == "InfraResource"}
    check("R11/A2 seed sends Kubernetes sidecars/batch to InfraResource, not C4",
          {"nightly-job", "multi-doc-job"} <= inames and "nightly-job" not in knames,
          f"infra={sorted(inames)} containers={sorted(knames)}")
    check("R11/A2 seed derives route-facing services from Gateway backendRefs",
          "admin-ui" in knames and all(n.get("evidence") for n in kg.get("nodes", []) if n.get("name") == "admin-ui"),
          f"containers={sorted(knames)}")

    st, r = req("POST", "/api/seed", {"name": "rel", "files": [
        {"path": "svc/main.py", "content": "print(1)\n"},
        {"path": "k8s/orch.yaml", "content": "kind: Deployment\nmetadata:\n  name: orch\n  labels:\n    app: orch\n"},
        {"path": "k8s/api.yaml", "content": "kind: Deployment\nmetadata:\n  name: api\n  labels:\n    app: api\n"
         "spec:\n  template:\n    spec:\n      containers:\n      - env:\n"
         "        - name: ORCH_URL\n          value: http://orch.dev.svc:8080\n"},
        {"path": "k8s/np.yaml", "content": "kind: NetworkPolicy\nmetadata:\n  name: np\n"
         "spec:\n  podSelector:\n    matchLabels:\n      app: orch\n  ingress:\n  - from:\n"
         "    - podSelector:\n        matchLabels:\n          app: api\n"},
    ]})
    rg = r.get("graph") or {}
    redges = {(e["source"].split("/")[-1], e["target"].split("/")[-1])
              for e in rg.get("edges", []) if e.get("type") == "depends_on"}
    check("R11/A2.5 seed derives service→service edges from standard deployment artifacts",
          st == 200 and ("api", "orch") in redges and r["validation"]["ok"] is True, f"{st} {sorted(redges)}")

    # R18.1 - relationship fidelity: Helm values, code HTTP clients, namespace-level flows
    st, r = req("POST", "/api/seed", {"name": "helmrel", "files": [
        {"path": "svc/main.py", "content": "print(1)\n"},
        {"path": "chart/Chart.yaml", "content": "name: mychart\nversion: 0.1.0\n"},
        {"path": "chart/values.yaml", "content": "app: api\npeer:\n  host: api\n"},
        {"path": "chart/templates/api.yaml", "content": "kind: Deployment\nmetadata:\n"
         "  name: {{ .Values.app }}\n  labels:\n    app: {{ .Values.app }}\n"},
        {"path": "chart/templates/orch.yaml", "content": "kind: Deployment\nmetadata:\n  name: orch\n"
         "  labels:\n    app: orch\nspec:\n  template:\n    spec:\n      containers:\n      - env:\n"
         "        - name: API_URL\n          value: http://{{ .Values.peer.host }}.dev.svc:8080\n"},
    ]})
    hg = r.get("graph") or {}
    hnames = {n.get("name") for n in hg.get("nodes", []) if n.get("type") == "Container"}
    hedges = {(e["source"].split("/")[-1], e["target"].split("/")[-1])
              for e in hg.get("edges", []) if e.get("type") == "depends_on"}
    check("R18.1 relations render Helm values before parsing",
          st == 200 and "api" in hnames and ("orch", "api") in hedges
          and r["validation"]["ok"] is True, f"{st} names={sorted(hnames)} edges={sorted(hedges)}")

    st, r = req("POST", "/api/seed", {"name": "httpclient", "files": [
        {"path": "svc/api/deploy.yaml", "content": "kind: Deployment\nmetadata:\n  name: api\n"
         "  labels:\n    app: api\n"},
        {"path": "svc/orch/deploy.yaml", "content": "kind: Deployment\nmetadata:\n  name: orch\n"
         "  labels:\n    app: orch\n"},
        {"path": "svc/api/main.py", "content": "import requests\n"
         "r = requests.get('http://orch.dev.svc:8080/run')\n"},
    ]})
    cg = r.get("graph") or {}
    cedges = {(e["source"].split("/")[-1], e["target"].split("/")[-1])
              for e in cg.get("edges", []) if e.get("type") == "depends_on"}
    check("R18.1 relations treat in-code HTTP clients as a confirming signal",
          st == 200 and ("api", "orch") in cedges and r["validation"]["ok"] is True, f"{st} {sorted(cedges)}")

    st, r = req("POST", "/api/seed", {"name": "nsflow", "files": [
        {"path": "svc/main.py", "content": "print(1)\n"},
        {"path": "k8s/api.yaml", "content": "kind: Deployment\nmetadata:\n  name: api\n"
         "  namespace: dev\n  labels:\n    app: api\n"},
        {"path": "k8s/orch.yaml", "content": "kind: Deployment\nmetadata:\n  name: orch\n"
         "  namespace: dev\n  labels:\n    app: orch\n"},
        {"path": "k8s/np.yaml", "content": "kind: CiliumNetworkPolicy\nmetadata:\n  name: np\n"
         "spec:\n  endpointSelector:\n    matchLabels:\n      app: orch\n  ingress:\n  - fromEndpoints:\n"
         "    - matchLabels:\n        io.kubernetes.pod.namespace: dev\n"},
    ]})
    ng = r.get("graph") or {}
    nedges = {(e["source"].split("/")[-1], e["target"].split("/")[-1])
              for e in ng.get("edges", []) if e.get("type") == "depends_on"}
    check("R18.1 relations resolve namespace-level policy flows via the ns→service map",
          st == 200 and ("api", "orch") in nedges and r["validation"]["ok"] is True, f"{st} {sorted(nedges)}")

    st, r = req("POST", "/api/seed", {"name": "comments", "files": [
        {"path": "svc/main.py", "content": "print(1)\n"},
        {"path": "k8s/api.yaml", "content": "# api service\napiVersion: apps/v1\nkind: Deployment\n"
         "metadata:\n  name: api\n  labels:\n    app: api\n"},
        {"path": "k8s/orch.yaml", "content": "# orch service\napiVersion: apps/v1\nkind: Deployment\n"
         "metadata:\n  name: orch\n  labels:\n    app: orch\n"
         "spec:\n  template:\n    spec:\n      containers:\n      - env:\n"
         "        - name: API_URL\n          value: http://api.dev.svc:8080\n"},
    ]})
    cmg = r.get("graph") or {}
    cmedges = {(e["source"].split("/")[-1], e["target"].split("/")[-1])
               for e in cmg.get("edges", []) if e.get("type") == "depends_on"}
    check("R18.1 relations parse manifests whose kind is not the first line",
          st == 200 and ("orch", "api") in cmedges and r["validation"]["ok"] is True, f"{st} {sorted(cmedges)}")

    st, r = req("POST", "/api/seed", {"name": "polname", "files": [
        {"path": "svc/main.py", "content": "print(1)\n"},
        {"path": "k8s/np.yaml", "content": "kind: NetworkPolicy\nmetadata:\n  name: frontend-egress-policy\n"
         "spec:\n  podSelector:\n    matchLabels:\n      app: frontend\n  egress:\n  - to:\n"
         "    - podSelector:\n        matchLabels:\n          app: backend\n"},
        {"path": "k8s/a.yaml", "content": "kind: Deployment\nmetadata:\n  name: frontend\n  labels:\n    app: frontend\n"},
        {"path": "k8s/b.yaml", "content": "kind: Deployment\nmetadata:\n  name: backend\n  labels:\n    app: backend\n"},
    ]})
    pg = r.get("graph") or {}
    pnames = {n.get("name") for n in pg.get("nodes", []) if n.get("type") == "Container"}
    pedges = {(e["source"].split("/")[-1], e["target"].split("/")[-1])
              for e in pg.get("edges", []) if e.get("type") == "depends_on"}
    check("R18.1 relations use app labels (not policy names) and honour egress direction",
          st == 200 and "frontend-egress-policy" not in pnames and ("frontend", "backend") in pedges
          and r["validation"]["ok"] is True, f"{st} names={sorted(pnames)} edges={sorted(pedges)}")

    st, r = req("POST", "/api/seed", {"name": "httpnames", "files": [
        {"path": "svc/llm-guard/deploy.yaml", "content": "kind: Deployment\nmetadata:\n  name: llm-guard\n"
         "  labels:\n    app: llm-guard\n"},
        {"path": "svc/workspace-svc/deploy.yaml", "content": "kind: Deployment\nmetadata:\n  name: workspace-svc\n"
         "  labels:\n    app: workspace-svc\n"},
        {"path": "svc/llm-guard/main.py", "content": "import os, requests\n"
         "a = requests.get('http://workspace-svc.dev.svc:8080/run')\n"
         "b = os.getenv('WORKSPACE_SVC_URL')\n"},
    ]})
    hng = r.get("graph") or {}
    hnedges = {(e["source"].split("/")[-1], e["target"].split("/")[-1])
               for e in hng.get("edges", []) if e.get("type") == "depends_on"}
    check("R18.1 relations attribute in-code clients to hyphenated/underscored service names",
          st == 200 and ("llm-guard", "workspace-svc") in hnedges and r["validation"]["ok"] is True,
          f"{st} {sorted(hnedges)}")

    st, r = req("POST", "/api/seed", {"name": "ownerdeep", "files": [
        {"path": "svc/platform-tools/deploy.yaml", "content": "kind: Deployment\nmetadata:\n"
         "  name: platform-tools\n  labels:\n    app: platform-tools\n"},
        {"path": "svc/llm-guard/deploy.yaml", "content": "kind: Deployment\nmetadata:\n  name: llm-guard\n"
         "  labels:\n    app: llm-guard\n"},
        {"path": "svc/workspace-svc/deploy.yaml", "content": "kind: Deployment\nmetadata:\n  name: workspace-svc\n"
         "  labels:\n    app: workspace-svc\n"},
        {"path": "platform-tools/llm-guard/main.py", "content": "import requests\n"
         "r = requests.get('http://workspace-svc.dev.svc:8080')\n"},
    ]})
    odg = r.get("graph") or {}
    odedges = {(e["source"].split("/")[-1], e["target"].split("/")[-1])
               for e in odg.get("edges", []) if e.get("type") == "depends_on"}
    check("R18.1 relations owns a code file by the path segment closest to it",
          st == 200 and ("llm-guard", "workspace-svc") in odedges
          and ("platform-tools", "workspace-svc") not in odedges
          and r["validation"]["ok"] is True, f"{st} {sorted(odedges)}")

    st, r = req("POST", "/api/seed", {"name": "nestedhelm", "files": [
        {"path": "svc/main.py", "content": "print(1)\n"},
        {"path": "chart/Chart.yaml", "content": "name: mychart\nversion: 0.1.0\n"},
        {"path": "chart/values.yaml", "content": "app: api\npeer:\n  host: api\n"},
        {"path": "chart/common-values.yaml", "content": "app: WRONG\npeer:\n  host: WRONG\n"},
        {"path": "chart/templates/deploy/api.yaml", "content": "kind: Deployment\nmetadata:\n"
         "  name: {{ .Values.app }}\n  labels:\n    app: {{ .Values.app }}\n"},
        {"path": "chart/templates/deploy/orch.yaml", "content": "kind: Deployment\nmetadata:\n  name: orch\n"
         "  labels:\n    app: orch\nspec:\n  template:\n    spec:\n      containers:\n      - env:\n"
         "        - name: API_URL\n          value: http://{{ .Values.peer.host }}.dev.svc:8080\n"},
    ]})
    nhg = r.get("graph") or {}
    nhnames = {n.get("name") for n in nhg.get("nodes", []) if n.get("type") == "Container"}
    nhedges = {(e["source"].split("/")[-1], e["target"].split("/")[-1])
               for e in nhg.get("edges", []) if e.get("type") == "depends_on"}
    check("R18.1 relations render nested template dirs with the exact values.yaml",
          st == 200 and "api" in nhnames and "WRONG" not in nhnames and ("orch", "api") in nhedges
          and r["validation"]["ok"] is True, f"{st} names={sorted(nhnames)} edges={sorted(nhedges)}")

    sys.path.insert(0, str(POC))
    from backend.relations import _flat_values as _fv
    _vals = _fv("svc:\n  ports:\n  - name: http\n  type: ClusterIP\ntag: v1#x\n")
    check("R18.1 relations parse nested/list Helm values and keep '#' inside scalars",
          _vals.get("svc.ports.name") == "http" and _vals.get("svc.type") == "ClusterIP"
          and _vals.get("tag") == "v1#x", str(_vals))

    # R11/A2.4 - the deterministic seed floor is preserved through the LLM base pass
    sys.path.insert(0, str(POC))
    import backend.runner as _runner
    _g = {"nodes": [
        {"id": "system://x", "type": "System", "name": "X", "parent": None, "evidence": []},
        {"id": "container://x/agent-broker-service", "type": "Container", "name": "Agent broker service", "parent": "system://x", "evidence": []},
    ], "edges": []}
    _seed = {"nodes": [
        {"id": "sys://x", "type": "System", "name": "X", "parent": None, "evidence": []},
        {"id": "container://x/agent-broker", "type": "Container", "name": "agent-broker", "parent": "sys://x", "evidence": ["deploy/ab.yaml"]},
        {"id": "container://x/orch", "type": "Container", "name": "orch", "parent": "sys://x", "evidence": ["deploy/orch.yaml"]},
        {"id": "infraresource://x/nightly", "type": "InfraResource", "name": "nightly-job", "parent": "sys://x", "evidence": ["deploy/nightly.yaml"]},
    ], "edges": []}
    _merged, _added = _runner._merge_seed_floor(_g, _seed)
    _cnames = {n["name"] for n in _merged["nodes"] if n["type"] == "Container"}
    _inames = {n["name"] for n in _merged["nodes"] if n["type"] == "InfraResource"}
    check("R11/A2.4 the deterministic seed floor is kept (deduped by name) through the base pass",
          _added == 2 and "orch" in _cnames and "agent-broker" not in _cnames
          and "nightly-job" in _inames
          and all(n.get("parent") == "system://x" for n in _merged["nodes"] if n["type"] in ("Container", "InfraResource")),
          f"added={_added} containers={sorted(_cnames)} infra={sorted(_inames)}")

    # R11/A2.4 - structural manifests survive the byte cap in collect_files
    from backend.context import collect_files as _cf
    with tempfile.TemporaryDirectory() as _td:
        _root = pathlib.Path(_td)
        (_root / "src").mkdir()
        for _i in range(25):
            (_root / "src" / f"f{_i}.py").write_text("x = 1\n" * 60000)
        (_root / "zz").mkdir()
        (_root / "zz" / "svc.yaml").write_text("kind: Deployment\nmetadata:\n  name: zz-svc\n")
        _got = {p for p, _ in _cf(_root)}
    check("R11/A2.4 collect_files keeps structural manifests past the byte cap",
          "zz/svc.yaml" in _got, f"has zz/svc.yaml = {'zz/svc.yaml' in _got}")

    # R11/A1.3 - the agent tool loop (deterministic, no live LLM)
    import agent.core as agent_core
    _calls = {"n": 0}

    def _fake_call(_llm, _messages):
        _calls["n"] += 1
        if _calls["n"] == 1:
            return {"content": '{"tool": "search", "args": {"query": "def"}}'}
        return {"content": json.dumps({"nodes": [
            {"id": "sys://u", "type": "System", "name": "u", "parent": None, "evidence": ["a.py"]}],
            "edges": []})}

    _orig_call = agent_core.call_llm
    agent_core.call_llm = _fake_call
    _seen: list = []
    try:
        _sess = agent_core.Session("u", [("a.py", "def f(): pass")], {"mode": "live", "max_repairs": 1})
        _sess.emit = lambda kind, text: _seen.append((kind, text))
        _loop_graph = _sess.ask("build the graph", include_files=True)
        _loop_ok = (any("tool `search`" in t for _k, t in _seen)
                    and (_loop_graph.get("nodes") or [{}])[0].get("id") == "sys://u"
                    and _calls["n"] >= 2)
    finally:
        agent_core.call_llm = _orig_call
    check("R11/A1.3 the agent executes a tool call and then the graph", _loop_ok,
          f"calls={_calls['n']} events={[t for _k, t in _seen][:4]}")

    # R11/A1.3 - graph ops through the gate (deterministic, in-process)
    _calls2 = {"n": 0}

    def _fake_call2(_llm, _messages):
        _calls2["n"] += 1
        if _calls2["n"] == 1:
            return {"content": json.dumps({"tool": "graph_apply", "args": {"operations": [
                {"op": "add_node", "node": {"id": "sys://g", "type": "System", "name": "g",
                                            "parent": None, "evidence": ["a.py"]}}]}})}
        return {"content": json.dumps({"nodes": [
            {"id": "sys://g", "type": "System", "name": "g", "parent": None, "evidence": ["a.py"]}],
            "edges": []})}

    _orig2 = agent_core.call_llm
    agent_core.call_llm = _fake_call2
    _seen2: list = []
    try:
        _s2 = agent_core.Session("g", [("a.py", "def f(): pass")], {"mode": "live", "max_repairs": 1})
        _s2.emit = lambda kind, text: _seen2.append((kind, text))
        _g2 = _s2.ask("build", include_files=True)
        _ok2 = (any("tool `graph_apply`" in t for _k, t in _seen2)
                and (_g2.get("nodes") or [{}])[0].get("id") == "sys://g")
    finally:
        agent_core.call_llm = _orig2
    check("R11/A1.3 the agent applies graph ops through the gate", _ok2,
          f"calls={_calls2['n']} events={[t for _k, t in _seen2][:4]}")

    # R11/A1.4 - repo tools give the agent a symbol map / defs / deps (retrieval)
    _calls_rc = {"n": 0}

    def _fake_call_rc(_llm, _messages):
        _calls_rc["n"] += 1
        if _calls_rc["n"] == 1:
            return {"content": '{"tool": "repo_map", "args": {}}'}
        return {"content": json.dumps({"nodes": [
            {"id": "system://r", "type": "System", "name": "r", "parent": None, "evidence": ["a.py"]}],
            "edges": []})}

    _orig_rc = agent_core.call_llm
    agent_core.call_llm = _fake_call_rc
    _seen_rc: list = []
    try:
        _sr = agent_core.Session("r", [("a.py", "def foo():\n    return 1\n"),
                                       ("b.js", "import {foo} from './a';\nexport function baz() {}\n")],
                                 {"mode": "live", "max_repairs": 1})
        _sr.emit = lambda kind, text: _seen_rc.append((kind, text))
        _gr = _sr.ask("map", include_files=True)
        _msgs = " ".join(str(m.get("content") or "") for m in _sr.messages)
        _ok_rc = (any("tool `repo_map`" in t for _k, t in _seen_rc) and "foo" in _msgs
                  and (_gr.get("nodes") or [{}])[0].get("id") == "system://r")
    finally:
        agent_core.call_llm = _orig_rc
    check("R11/A1.4 repo_map gives the agent a symbol map", _ok_rc,
          f"events={[t for _k, t in _seen_rc][:3]}")

    # R11/A7 - retrieval-first sends a repo map, not the full source
    _captured = {}

    def _fake_ret(_l, _m):
        _captured["msgs"] = _m
        return {"content": json.dumps({"nodes": [
            {"id": "system://x", "type": "System", "name": "x", "parent": None, "evidence": ["svc/a.py"]}],
            "edges": []})}

    _orig_ret = agent_core.call_llm
    agent_core.call_llm = _fake_ret
    try:
        _rr = agent_core.Session("x", [("svc/a.py", "SECRET_BODY_MARKER = 1\ndef foo():\n    return 1\n")],
                                 {"mode": "live", "retrieval": True, "max_repairs": 1})
        _rr.emit = lambda *a: None
        _rr.ask("build", include_files=True)
        _base = " ".join(str(m.get("content") or "") for m in _captured.get("msgs", []))
        _ok_ret = ("## Repository map" in _base and "svc/a.py" in _base and "foo" in _base
                   and "SECRET_BODY_MARKER" not in _base)
    finally:
        agent_core.call_llm = _orig_ret
    check("R11/A7 retrieval-first sends a repo map, not the full source", _ok_ret, _base[:160])

    # R11: the runner must mirror the mode/retrieval flags onto cfg.llm, because the
    # session rebuilds its llm from cfg — a flag set only on the runner-side llm is lost
    from backend.runner import _mirror_session_flags, _open_session
    _cfg_m = {"llm": {"mode": "live"}, "agent": {"max_repairs": 1}}
    _mirror_session_flags(_cfg_m, {"allowed_tools": ["read"], "retrieval": True})
    check("R11 the runner mirrors retrieval/allowed_tools into cfg.llm",
          _cfg_m["llm"].get("retrieval") is True and _cfg_m["llm"].get("allowed_tools") == ["read"],
          str(_cfg_m["llm"]))
    _cfg_off = {"llm": {}}
    _mirror_session_flags(_cfg_off, {"allowed_tools": None, "retrieval": False})
    check("R11 retrieval stays off when agent_retrieval is false (rollback lever)",
          _cfg_off["llm"].get("retrieval") is False, str(_cfg_off["llm"]))
    _sess_ret = _open_session({"kind": "builtin", "id": "builtin"}, "r", [("a.py", "x")],
                              _cfg_m, None, lambda *a: None, "local")
    check("R11 the session reads the retrieval flag from cfg.llm",
          _sess_ret is not None and getattr(_sess_ret, "_session", None).retrieval is True,
          str(getattr(_sess_ret, "_session", None)))

    # R11/A5 - requirement extraction from documents (synthesis), deterministic
    _calls3 = {"n": 0}

    def _fake_call3(_llm, _messages):
        _calls3["n"] += 1
        if _calls3["n"] == 1:
            return {"content": '{"tool": "req_extract", "args": {}}'}
        return {"content": json.dumps({"nodes": [
            {"id": "sys://d", "type": "System", "name": "d", "parent": None,
             "evidence": ["00-description.md"]}], "edges": []})}

    _orig3 = agent_core.call_llm
    agent_core.call_llm = _fake_call3
    _seen3: list = []
    try:
        _s3 = agent_core.Session("d", [("00-description.md", "The service must store approvals.")],
                                 {"mode": "live", "max_repairs": 1})
        _s3.emit = lambda kind, text: _seen3.append((kind, text))
        _g3 = _s3.ask("design the architecture", include_files=True)
        _ok3 = (any("tool `req_extract`" in t for _k, t in _seen3)
                and (_g3.get("nodes") or [{}])[0].get("id") == "sys://d")
    finally:
        agent_core.call_llm = _orig3
    check("R11/A5 the agent can extract requirements from documents", _ok3,
          f"calls={_calls3['n']} events={[t for _k, t in _seen3][:4]}")

    # R11/A6 - tool permissions: a tool outside `allowed_tools` is refused
    _calls4 = {"n": 0}

    def _fake_call4(_llm, _messages):
        _calls4["n"] += 1
        if _calls4["n"] == 1:
            return {"content": '{"tool": "list", "args": {}}'}
        return {"content": json.dumps({"nodes": [
            {"id": "system://p", "type": "System", "name": "p", "parent": None, "evidence": ["a.py"]}],
            "edges": []})}

    _orig4 = agent_core.call_llm
    agent_core.call_llm = _fake_call4
    _seen4: list = []
    try:
        _s4 = agent_core.Session("p", [("a.py", "x")],
                                 {"mode": "live", "max_repairs": 1, "allowed_tools": ["read"]})
        _s4.emit = lambda kind, text: _seen4.append((kind, text))
        _g4 = _s4.ask("x", include_files=True)
        _msg_text = " ".join(str(m.get("content") or "") for m in _s4.messages)
        _ok4 = ("not permitted" in _msg_text and (_g4.get("nodes") or [{}])[0].get("id") == "system://p"
                and any("denied by policy" in t for _k, t in _seen4))
    finally:
        agent_core.call_llm = _orig4
    check("R11/A6 the agent refuses a tool outside the permission set", _ok4,
          f"calls={_calls4['n']} events={[t for _k, t in _seen4][:4]}")

    # R11/A6 - an LLM call budget stops a runaway loop
    _orig5 = agent_core.call_llm
    agent_core.call_llm = lambda _l, _m: {"content": '{"tool": "list", "args": {}}'}
    _budget_raised = False
    try:
        _s5 = agent_core.Session("b", [("a.py", "x")],
                                 {"mode": "live", "max_repairs": 0, "max_llm_calls": 1})
        _s5.emit = lambda *a: None
        try:
            _s5.ask("x", include_files=True)
        except ValueError as exc:
            _budget_raised = "budget exceeded" in str(exc)
    finally:
        agent_core.call_llm = _orig5
    check("R11/A6 the agent enforces an LLM call budget", _budget_raised, str(_budget_raised))

    # R11/A6.2 - a token budget stops a runaway loop (approximate chars/4)
    _orig_tb = agent_core.call_llm
    agent_core.call_llm = lambda _l, _m: {"content": '{"tool": "list", "args": {}}' + " " * 400}
    _tb_raised = False
    try:
        _stb = agent_core.Session("t", [("a.py", "x")],
                                  {"mode": "live", "max_repairs": 0, "max_tokens_budget": 5})
        _stb.emit = lambda *a: None
        try:
            _stb.ask("x", include_files=True)
        except ValueError as exc:
            _tb_raised = "token budget exceeded" in str(exc)
    finally:
        agent_core.call_llm = _orig_tb
    check("R11/A6 the agent enforces a token budget", _tb_raised, str(_tb_raised))

    # R11/A4 - agent modes select the allowed tool set
    from backend import runner as _runner
    check("R11/A4 agent modes restrict the tool set",
          _runner.mode_tools("reconstruct") is None
          and _runner.mode_tools("explore") == ["list", "read", "search", "req_extract"]
          and _runner.mode_tools("nonsense") is None,
          str(_runner.MODE_TOOLS))
    check("R11/A4 plan mode is read-only",
          _runner.mode_tools("plan") is not None and "graph_apply" not in _runner.mode_tools("plan"),
          str(_runner.mode_tools("plan")))

    # R11/A4.2 - trimming keeps a condensed-memory marker
    _mem = agent_core.Session("m", [("a.py", "x")], {"mode": "live", "max_context_chars": 400})
    _mem.messages = [{"role": "user", "content": "base " + "x" * 400}] + \
        [{"role": "user", "content": f"turn {i} " + "y" * 200} for i in range(6)]
    _mem._fit()
    _mt = " ".join(str(m.get("content") or "") for m in _mem.messages)
    check("R11/A4 trimming keeps a condensed-memory marker", "[condensed:" in _mt, _mt[:120])

    # R11/A4++ - parallel aspect subagents merge serially and safely (deterministic)
    from backend import parallel as _parallel
    from backend.aspect_pass import enforce_aspect
    from backend.metamodel import ASPECTS as _ASPEC
    from backend.graph_schema import validate_graph as _vg
    pbase = {"nodes": [
        {"id": "system://p", "type": "System", "name": "p", "parent": None},
        {"id": "component://p/a", "type": "Component", "name": "a", "parent": "system://p"}], "edges": []}

    def _p_run_one(aspect):
        if aspect == "data":
            return {"nodes": pbase["nodes"] + [{"id": "data://p/Order", "type": "DataEntity",
                    "name": "Order", "parent": "component://p/a", "evidence": ["x.py"]}], "edges": []}
        if aspect == "interface":
            return {"nodes": pbase["nodes"] + [{"id": "iface://p/api", "type": "Interface",
                    "name": "api", "parent": "component://p/a", "evidence": ["x.py"]}], "edges": []}
        raise RuntimeError("subagent boom")

    def _p_merge(g, aspect, candidate):
        merged_g, rep = enforce_aspect(g, candidate, aspect, _ASPEC, max_nodes=0)
        return (merged_g, rep) if _vg(merged_g)["ok"] else (g, {"added_nodes": []})

    pg, preps = _parallel.run_aspects_parallel(
        pbase, ["data", "interface", "behavior"], _p_run_one, _p_merge, max_workers=3)
    pids = {n["id"] for n in pg["nodes"]}
    check("R11/A4 parallel aspect subagents merge validated aspects in order",
          "data://p/Order" in pids and "iface://p/api" in pids and _vg(pg)["ok"]
          and "behavior" not in preps and set(preps) == {"data", "interface"},
          f"ids={sorted(pids)} reports={sorted(preps)}")

    put_config({"context": {"aspect_parallel": True}})
    _, cfg_par = req("GET", "/api/config")
    check("R11/A4 aspect_parallel is configurable (round-trip)",
          (cfg_par.get("context") or {}).get("aspect_parallel") is True,
          str(cfg_par.get("context"))[:120])
    put_config({"context": {"aspect_parallel": False}})

    # H1 (C4) - hierarchical scope model: levels, subtree, bounded summary, aggregation
    from backend import scope as _scope
    _h1 = {"nodes": [
        {"id": "system://s", "type": "System", "name": "s", "parent": None},
        {"id": "container://s/c1", "type": "Container", "name": "c1", "parent": "system://s"},
        {"id": "container://s/c2", "type": "Container", "name": "c2", "parent": "system://s"},
        {"id": "component://s/c1.a", "type": "Component", "name": "a", "parent": "container://s/c1"},
        {"id": "component://s/c1.b", "type": "Component", "name": "b", "parent": "container://s/c1"},
        {"id": "module://s/c1/a/x.py", "type": "Module", "name": "x.py", "parent": "component://s/c1.a"},
        {"id": "module://s/c1/b/y.py", "type": "Module", "name": "y.py", "parent": "component://s/c1.b"},
    ], "edges": [
        {"source": "module://s/c1/a/x.py", "target": "module://s/c1/b/y.py", "type": "depends_on"},
        {"source": "component://s/c1.a", "target": "component://s/c1.b", "type": "calls"},
    ]}
    check("H1 levels: System=1 Container=2 Component=3 Module=4",
          _scope.level_of({"type": "System"}) == 1 and _scope.level_of({"type": "Container"}) == 2
          and _scope.level_of({"type": "Component"}) == 3 and _scope.level_of({"type": "Module"}) == 4,
          "levels")
    check("H1 scope_ids returns the subtree only",
          _scope.scope_ids(_h1["nodes"], "container://s/c1") == {
              "container://s/c1", "component://s/c1.a", "component://s/c1.b",
              "module://s/c1/a/x.py", "module://s/c1/b/y.py"},
          str(_scope.scope_ids(_h1["nodes"], "container://s/c1")))
    _big = {"nodes": [_h1["nodes"][0]] + [
        {"id": f"module://s/m{i}", "type": "Module", "name": f"m{i}", "parent": "system://s"}
        for i in range(5000)], "edges": []}
    _bsum = _scope.scope_summary(_big, "system://s", max_children=40, max_chars=8000)
    check("H1 scope_summary is bounded (no whole-graph dump)", len(_bsum) <= 8000, f"len={len(_bsum)}")
    _hp = json.loads(_scope.scope_summary(_h1, "container://s/c1"))
    _hp_ids = {n["id"] for n in _hp["nodes"]}
    check("H1 scope_summary is a bounded {nodes,edges} view of the scope",
          _hp["scope"] == "container://s/c1"
          and {"container://s/c1", "component://s/c1.a", "component://s/c1.b"} <= _hp_ids
          and "module://s/c1/a/x.py" not in _hp_ids
          and any(e["type"] == "calls" for e in _hp["edges"]), json.dumps(_hp)[:160])
    _agg = _scope.aggregate(_h1, "container://s/c1")
    check("H1 aggregate rolls a cross-child edge up to a boundary edge with a count",
          any(b["source"] == "component://s/c1.a" and b["target"] == "component://s/c1.b"
              and b["type"] == "calls" and b["count"] == 1 for b in _agg["boundary_edges"]),
          str(_agg["boundary_edges"]))

    # H2 - the aspect pass is scope-bounded: a large graph yields a small prompt
    from backend.metamodel import ASPECTS as _ASP2
    from backend.prompt import build_aspect_prompt as _bap
    _scopes = _scope.aspect_scopes(_big["nodes"], _ASP2["interface"], max_scopes=40)
    _sp = _scope.scope_summary(_big, _scopes[0]["id"], max_chars=40000) if _scopes else ""
    _spr = _bap("big", "interface", _ASP2["interface"]["node_types"],
                list(_ASP2["interface"]["edge_types"]), {"Interface": ["Component"]},
                _sp, 3, retrieval=True, scope=(_scopes[0]["id"] if _scopes else None))
    check("H2 an aspect pass is scoped and bounded (never the whole graph)",
          bool(_scopes) and len(_spr) < 20000 and "## Scope (C4)" in _spr,
          f"scopes={len(_scopes)} prompt_len={len(_spr)}")

    # H4 - aggregation metrics: how the flat model collapses per C4 level
    from backend.scope import aggregation_metrics as _aggm
    _am = _aggm(_h1)
    check("H4 aggregation metrics report the per-level collapse",
          _am["1"]["nodes"] == 1 and _am["2"]["nodes"] == 3 and _am["4"]["nodes"] == 7
          and _am["3"]["edges"] == 2 and _am["2"]["edges"] == 0, str(_am))
    from backend.merge import coverage_report as _cov
    _rep = _cov(_h1)
    check("H4 the coverage report carries the aggregation section",
          _rep.get("aggregation", {}).get("4", {}).get("nodes") == 7,
          str(_rep.get("aggregation"))[:140])

    # G4 - aspect nodes are *content* inside the backbone: a level shows components,
    # not every interface/operation/data element.
    _g4 = {"nodes": [
        {"id": "system://g", "type": "System", "name": "g", "parent": None},
        {"id": "container://g/c", "type": "Container", "name": "c", "parent": "system://g"},
        {"id": "component://g/c.x", "type": "Component", "name": "x", "parent": "container://g/c"},
        {"id": "iface://g/c.x", "type": "Interface", "name": "api", "parent": "component://g/c.x"},
        {"id": "operation://g/c.x/0", "type": "Operation", "name": "GET /", "parent": "iface://g/c.x"},
    ], "edges": []}
    check("G4 aspect nodes roll up into their backbone owner (level shows components)",
          _aggm(_g4)["3"]["nodes"] == 3 and _aggm(_g4)["2"]["nodes"] == 2, str(_aggm(_g4)))

    # G1 - nested C4 group boxes (boundaries) derived from the hierarchy
    from backend.scope import groups as _groups
    _gs = {g["id"]: g for g in _groups(_h1)}
    check("G1 groups: one boundary per parent, with its visible children",
          set(_gs) == {"system://s", "container://s/c1", "component://s/c1.a", "component://s/c1.b"}
          and _gs["system://s"]["members"] == ["container://s/c1", "container://s/c2"]
          and _gs["component://s/c1.a"]["parent"] == "container://s/c1", str(list(_gs)))
    _gc = _groups(_h1, ["container://s/c1", "container://s/c2"])
    check("G1 groups nest and respect the visible set (a level view)",
          len(_gc) == 1 and _gc[0]["id"] == "system://s"
          and _gc[0]["members"] == ["container://s/c1", "container://s/c2"]
          and _gc[0]["parent"] is None, str(_gc))

    # PRJ - deleting a project removes it AND its data (model/runs); the model
    # migration must not resurrect the project afterwards
    req("PUT", "/api/models/prjmodel", {"graph": {"nodes": [
        {"id": "sys://p", "type": "System", "parent": None, "evidence": ["a"]}], "edges": []}})
    st_pj, pj = req("POST", "/api/projects", {"name": "prjdel", "model": "prjmodel"})
    pj_id = (pj.get("project") or {}).get("id")
    check("PRJ a project can be created with a model", st_pj == 200 and pj_id == "prjdel", str(pj)[:120])
    st_dj, dj = req("DELETE", f"/api/projects/{pj_id}")
    _, listing_after = req("GET", "/api/projects")
    ids_after = [p.get("id") for p in (listing_after.get("projects") or [])]
    st_m, _ = req("GET", "/api/models/prjmodel")
    check("PRJ deleting a project removes it and its model (no re-migration)",
          st_dj == 200 and dj.get("ok") is True and pj_id not in ids_after and st_m == 404,
          f"gone={pj_id not in ids_after} model={st_m} ids={ids_after[:8]}")
    st_pj2, pj2 = req("POST", "/api/projects", {"name": "tempdel"})
    temp_id = (pj2.get("project") or {}).get("id")
    st_dj2, _ = req("DELETE", f"/api/projects/{temp_id}")
    _, listing2 = req("GET", "/api/projects")
    check("PRJ a model-less project can be deleted",
          st_dj2 == 200 and temp_id not in [p.get("id") for p in (listing2.get("projects") or [])], str(temp_id))
    st_404, _ = req("DELETE", "/api/projects/nope-nope")
    check("PRJ deleting an unknown project is 404", st_404 == 404, str(st_404))

    # R16.2/PRJ - the shared-model guard compares normalized names, so deleting a
    # project whose model string resolves to the same file as another project's
    # model must not unlink that model from under the other project.
    req("PUT", "/api/models/shared-model", {"graph": {"nodes": [
        {"id": "sys://sm", "type": "System", "parent": None, "evidence": ["a"]}], "edges": []}})
    st_sa, pa = req("POST", "/api/projects", {"name": "praw", "model": "shared model"})
    st_sb, pb = req("POST", "/api/projects", {"name": "pnorm", "model": "shared-model"})
    pa_id = (pa.get("project") or {}).get("id")
    pb_id = (pb.get("project") or {}).get("id")
    req("DELETE", f"/api/projects/{pa_id}")
    st_keep, _ = req("GET", "/api/models/shared-model")
    check("PRJ a model shared under a normalized name survives another project's delete",
          st_sa == 200 and st_sb == 200 and st_keep == 200, f"keep={st_keep} pa={pa_id}")
    # clean up so a re-run on the same server starts from the same state
    req("DELETE", f"/api/projects/{pb_id}")

    # R11/repair - a formally invalid graph is sanitised (bad edges dropped)
    from backend.graph_schema import sanitize_graph as _san
    badg = {"nodes": [
        {"id": "sys://s", "type": "System", "name": "s", "parent": None},
        {"id": "container://s/a", "type": "Container", "name": "a", "parent": "sys://s"},
        {"id": "container://s/b", "type": "Container", "name": "b", "parent": "sys://s"}],
        "edges": [{"source": "container://s/a", "target": "container://s/b", "type": "reads"}]}
    fixed_g, dropped = _san(badg)
    check("R11 sanitize drops invalid cross-aspect edges",
          dropped >= 1 and _vg(fixed_g)["ok"] and not fixed_g["edges"],
          f"dropped={dropped} edges={len(fixed_g['edges'])}")

    # Ф2.3/Ф2.4 - aggregation interfaces + requirement coverage
    spectest = {"nodes": [
        {"id": "sys://s", "type": "System", "parent": None, "evidence": ["a.py"]},
        {"id": "component://s/svc", "type": "Component", "parent": "sys://s", "evidence": ["svc.py"]},
        {"id": "iface://s/a", "type": "Interface", "parent": "component://s/svc", "evidence": ["svc.py"]},
        {"id": "iface://s/b", "type": "Interface", "parent": "component://s/svc", "evidence": ["svc.py"]},
        {"id": "agg://s/channel", "type": "AggregationInterface", "parent": "sys://s", "contract": "iface://s/a", "evidence": ["svc.py"]},
        {"id": "req://REG-1", "type": "Requirement", "parent": None, "evidence": ["docs.md"]},
    ], "edges": [
        {"source": "iface://s/a", "target": "agg://s/channel", "type": "aggregates"},
        {"source": "iface://s/b", "target": "agg://s/channel", "type": "aggregates"},
        {"source": "component://s/svc", "target": "iface://s/a", "type": "exposes"},
        {"source": "req://REG-1", "target": "component://s/svc", "type": "satisfies"},
    ]}
    st, r = req("PUT", "/api/models/spectest", {"graph": spectest})
    check("Ф2.3 model with aggregation accepted", st == 200 and r.get("ok") is True, str(r.get("validation", {}).get("errors")))

    st, aggs = req("GET", "/api/models/spectest/aggregations")
    agg = (aggs.get("aggregations") or [{}])[0]
    check("Ф2.3 aggregation listed with members+contract",
          st == 200 and len(agg.get("members", [])) == 2 and agg.get("contract") == "iface://s/a", str(agg))

    st, cov = req("GET", "/api/models/spectest/coverage")
    c = cov.get("coverage") or {}
    check("Ф2.4 coverage computed", st == 200 and c.get("requirements") == 1 and c.get("covered") == 1 and c.get("ratio") == 1.0, str(c))

    bad_agg = {"nodes": [
        {"id": "sys://s", "type": "System", "parent": None, "evidence": ["a.py"]},
        {"id": "agg://s/x", "type": "AggregationInterface", "parent": "sys://s", "evidence": ["a.py"]},
    ], "edges": []}
    st, r = req("PUT", "/api/models/badagg", {"graph": bad_agg})
    check("Ф2.3 empty aggregation rejected (422)", st == 422 and r.get("ok") is False, str(st))

    # S3 - two-pass code + docs, merge + deviations + source filter data
    put_config({"context": {"compare_docs": True}})
    snap, events = run_and_wait(REPO, "builtin")
    graph = snap.get("graph") or {}
    sources = [tuple(n.get("sources", [])) for n in graph.get("nodes", [])]
    devs = [n for n in graph.get("nodes", []) if n.get("deviation")]
    check("S3 docs pass executed", bool((snap.get("meta") or {}).get("docs_pass")))
    check("S3 merged sources include code+docs", ("code", "docs") in sources, str(set(sources)))
    check("S3 deviations flagged", len(devs) > 0, f"deviations={len(devs)}")
    check("S3 merge event present", any("merged code + docs" in e.get("text", "") for e in events))

    # S8 - validation surface + validation tool route
    status, _ = req("POST", "/sandbox/validate/deadbeef?token=x", {"graph": {"nodes": []}})
    check("S8 validate tool rejects unknown job (404)", status == 404, str(status))
    sys.path.insert(0, str(POC))
    from backend.graph_schema import validate_graph  # noqa: E402
    good = {"nodes": [{"id": "sys://a", "type": "System", "parent": None, "evidence": ["a.py"]}], "edges": []}
    bad = {"nodes": [{"id": "sys://a", "type": "System", "parent": None}, {"id": "b", "type": "Nope", "parent": "a"}], "edges": []}
    check("S8 validator accepts a valid graph", validate_graph(good)["ok"] is True)
    check("S8 validator rejects an invalid graph", validate_graph(bad)["ok"] is False)

    # S6 - shared volume API
    _, vol = req("GET", "/api/volume")
    check("S6 volume info available", bool(vol.get("name")), str(vol))
    status, reset = req("POST", "/api/volume/reset")
    check("S6 volume reset ok", status == 200 and reset.get("ok") is True, str(reset))

    # Ф1.1/Ф1.2 - agent manifest + sandbox limits
    entries = agents.get("agents", [])
    check("Ф1.1 registry entries carry kind+limits",
          len(entries) >= 2 and all("kind" in a and "limits" in a for a in entries),
          str([(a.get("id"), a.get("kind")) for a in entries]))
    if DATA:
        check("Ф1.1 agent manifest created on disk", (pathlib.Path(DATA) / "agents.json").exists())

    if STUB_STATE:
        argv_log = pathlib.Path(STUB_STATE) / "argv.log"
        argv_log.unlink(missing_ok=True)
        put_config({"agent": {"runner": "docker"}, "llm": {"mode": "mock"}, "context": {"compare_docs": False}})
        snap, _ = run_and_wait(REPO, "builtin", timeout=60)
        argv = argv_log.read_text() if argv_log.exists() else ""
        check("Ф1.2 sandbox limits applied to docker run",
              "--pids-limit 256" in argv and "--security-opt no-new-privileges" in argv,
              argv[:200])
        check("Ф1.2 run meta records limits", bool((snap.get("meta") or {}).get("limits")),
              str((snap.get("meta") or {}).get("limits")))
        _, cfg_now = req("GET", "/api/config")
        master = (cfg_now.get("gateway") or {}).get("token") or ""
        check("Ф1.3 container gets a lease, not the master token",
              bool(master) and master not in argv, "master token leaked into the container")

    # gateway auth
    status, _ = req("POST", "/llm/v1/chat/completions", {"model": "m", "messages": []})
    check("gateway rejects missing token (401)", status == 401, str(status))
    status, _ = req("POST", "/llm/v1/chat/completions", {"model": "m", "messages": []},
                    headers={"Authorization": "Bearer wrong"})
    check("gateway rejects wrong token (401)", status == 401, str(status))

    # Ф1.3 - gateway leases / audit / per-lease quota
    _, gw = req("GET", "/api/gateway")
    check("Ф1.3 gateway info exposed", "quota_per_lease" in gw and "leases_active" in gw, str(gw))
    _, cfg_g = req("GET", "/api/config")
    master = (cfg_g.get("gateway") or {}).get("token") or ""
    st, lease = req("POST", "/api/gateway/lease", {"agent": "builtin"})
    lease_token = lease.get("token")
    check("Ф1.3 lease issued", st == 200 and bool(lease_token), str(lease))
    check("Ф1.3 lease token differs from master", bool(lease_token) and lease_token != master)
    st_ok, _ = req("POST", "/llm/v1/chat/completions", {"model": "m", "messages": []},
                   headers={"Authorization": "Bearer " + str(lease_token)})
    check("Ф1.3 lease token authenticates (not 401)", st_ok != 401, str(st_ok))
    _, audit = req("GET", "/api/gateway/audit")
    entries = audit.get("audit") or []
    check("Ф1.3 audit recorded", len(entries) >= 1, str(entries[:1]))
    check("Ф1.3 audit carries no secrets", all("api_key" not in json.dumps(e) for e in entries))
    check("Ф1.3 audit attributes the principal", any(e.get("principal") for e in entries), str(entries[:1]))

    put_config({"gateway": {"quota_per_lease": 1}})
    _, lease2 = req("POST", "/api/gateway/lease", {"agent": "builtin"})
    t2 = str(lease2.get("token"))
    r1, _ = req("POST", "/llm/v1/chat/completions", {"model": "m", "messages": []}, headers={"Authorization": "Bearer " + t2})
    r2, _ = req("POST", "/llm/v1/chat/completions", {"model": "m", "messages": []}, headers={"Authorization": "Bearer " + t2})
    check("Ф1.3 per-lease quota enforced (429 on 2nd)", r1 != 401 and r2 == 429, f"first={r1} second={r2}")
    put_config({"gateway": {"quota_per_lease": 0}})

    # Ф1.4 - persistent runs
    _, runs_list = req("GET", "/api/runs")
    check("Ф1.4 runs list exposed", isinstance(runs_list.get("runs"), list), str(runs_list)[:120])
    if DATA:
        rd = pathlib.Path(DATA) / "runs"
        files = sorted(rd.glob("*.json")) if rd.exists() else []
        check("Ф1.4 completed runs persisted on disk", len(files) >= 1, str(rd))
        if files:
            rec = json.loads(files[0].read_text())
            check("Ф1.4 run record has repo+status", bool(rec.get("repo")) and bool(rec.get("status")), str(rec)[:140])

    crafted = "deadbeefdeadbeef"
    if DATA:
        rd = pathlib.Path(DATA) / "runs"
        rd.mkdir(parents=True, exist_ok=True)
        (rd / f"{crafted}.json").write_text(json.dumps({
            "id": crafted, "repo": "crafted-repo", "agent": "builtin", "status": "done",
            "created": 0, "updated": 0, "events": [{"ts": 0, "type": "status", "text": "persisted"}],
            "event_count": 1, "graph": None, "validation": {"ok": True}, "error": None, "meta": {},
        }))
    st, loaded = req("GET", f"/api/runs/{crafted}")
    check("Ф1.4 run loaded from disk (restart-safe)", st == 200 and loaded.get("id") == crafted and loaded.get("repo") == "crafted-repo",
          str(loaded)[:140])
    _, runs_list2 = req("GET", "/api/runs")
    ids2 = [r.get("id") for r in (runs_list2.get("runs") or [])]
    check("Ф1.4 runs list includes persisted run", crafted in ids2, str(ids2[:6]))

    # S5 - cancel a running (docker-path) run
    if STUB_STATE:
        pathlib.Path(STUB_STATE, "slow").write_text("1")
        try:
            put_config({"agent": {"runner": "docker"}, "llm": {"mode": "mock"}})
            _, resp = req("POST", "/api/reconstruct", {"repo": REPO, "agent": "builtin"})
            run_id = resp.get("run_id")
            time.sleep(1.5)
            req("POST", f"/api/runs/{run_id}/cancel")
            deadline = time.time() + 30
            status = "running"
            while time.time() < deadline:
                _, snap = req("GET", f"/api/runs/{run_id}")
                status = snap.get("status")
                if status != "running":
                    break
                time.sleep(0.4)
            check("S5 cancel stops a running agent", status == "cancelled", str(status))
        finally:
            pathlib.Path(STUB_STATE, "slow").unlink(missing_ok=True)

    # S9 - error surfaced for unreachable LLM (live, local runner)
    put_config({"llm": {"mode": "live", "base_url": "http://127.0.0.1:9/v1", "model": "x", "timeout": 3},
                "agent": {"runner": "local"}})
    snap, _ = run_and_wait(REPO, "builtin", timeout=40)
    check("S9 failed run surfaces an error", snap.get("status") == "error" and bool(snap.get("error")),
          f"status={snap.get('status')} error={str(snap.get('error'))[:80]}")

    # S10 - demo fixture is valid
    demo_path = POC / "frontend" / "demo.json"
    demo = json.loads(demo_path.read_text()) if demo_path.exists() else {}
    check("S10 demo.json present and valid", bool(demo.get("graph", {}).get("nodes")) and bool(demo.get("validation")))

    # Ф2.5/Ф2.6 - aspects: metamodel aspects + aspects demo model validity
    check("Ф2.5 metamodel exposes aspects", len(mm.get("aspects") or {}) >= 8, str(list((mm.get("aspects") or {}).keys())))
    aspects_path = POC / "frontend" / "demo-aspects.json"
    aspects_demo = json.loads(aspects_path.read_text()) if aspects_path.exists() else {}
    st, r = req("POST", "/api/validate", {"graph": aspects_demo.get("graph", {})})
    check("Ф2.6 aspects demo model is valid", st == 200 and r["validation"]["ok"] is True,
          str((r.get("validation") or {}).get("errors")[:3]))

    # Ф3.1 - aspect-aware extraction
    ext_files = [
        {"path": "svc.py", "content": "def charge(order):\n    return order\n\ndef refund(order):\n    return order\n"},
        {"path": "models.py", "content": "@dataclass\nclass Order:\n    id: int\n"},
    ]
    st, ex = req("POST", "/api/extract", {"files": ext_files})
    etypes = sorted({n["type"] for n in (ex.get("nodes") or [])})
    check("Ф3.1 extract finds aspect nodes",
          st == 200 and "Interface" in etypes and "Operation" in etypes and "DataEntity" in etypes, str(etypes))
    put_config({"llm": {"mode": "mock"}, "agent": {"runner": "local"},
                "context": {"compare_docs": False, "extract_aspects": True}})
    snap_x, _ = run_and_wait(REPO, "builtin")
    gtypes = {n["type"] for n in (snap_x.get("graph") or {}).get("nodes", [])}
    check("Ф3.1 reconstruction is aspect-aware", "Interface" in gtypes, str(sorted(gtypes)))

    # Ф3.1 - extraction must never invent a dangling parent/edge (regression):
    # the owning component comes from the graph; files with no owner must
    # anchor to an existing node instead of a fabricated `component://` id.
    anchor_graph = {"nodes": [
        {"id": "system://app", "type": "System", "name": "app", "parent": None, "evidence": []},
        {"id": "component://app/svc", "type": "Component", "name": "svc.py",
         "parent": "system://app", "evidence": ["svc.py"]},
    ], "edges": []}
    mixed_files = [
        {"path": "svc.py", "content": "def charge(order):\n    return order\n"},
        {"path": "tests/api/test_api.py", "content": "def helper(x):\n    return x\n"},
    ]
    st, ex2 = req("POST", "/api/extract", {"files": mixed_files, "graph": anchor_graph})
    known = {n["id"] for n in anchor_graph["nodes"]} | {n["id"] for n in (ex2.get("nodes") or [])}
    bad_parent = [n["id"] for n in (ex2.get("nodes") or []) if n.get("parent") and n["parent"] not in known]
    bad_edge = [e for e in (ex2.get("edges") or [])
                if e.get("source") not in known or e.get("target") not in known]
    svc_iface = next((n for n in (ex2.get("nodes") or []) if n.get("id") == "iface://app/svc.py"), None)
    check("Ф3.1 extraction has no dangling parents/edges",
          st == 200 and not bad_parent and not bad_edge, str(bad_parent or bad_edge)[:220])
    check("Ф3.1 extraction anchors an owned file to its component",
          svc_iface is not None and svc_iface.get("parent") == "component://app/svc", str(svc_iface)[:220])

    # Ф3.1 - when several owners claim a file, the most specific one wins
    # (Component over its Container over the System root), not the first seen.
    specific_graph = {"nodes": [
        {"id": "system://app", "type": "System", "name": "app", "parent": None, "evidence": []},
        {"id": "container://app", "type": "Container", "name": "app", "parent": "system://app",
         "evidence": ["mod.py"]},
        {"id": "component://app/mod", "type": "Component", "name": "mod.py",
         "parent": "container://app", "evidence": ["mod.py"]},
    ], "edges": []}
    st, ex3 = req("POST", "/api/extract",
                  {"files": [{"path": "mod.py", "content": "def run():\n    return 1\n"}],
                   "graph": specific_graph})
    mod_iface = next((n for n in (ex3.get("nodes") or []) if n.get("id") == "iface://app/mod.py"), None)
    check("Ф3.1 extraction prefers the most specific owner",
          st == 200 and mod_iface is not None and mod_iface.get("parent") == "component://app/mod",
          str(mod_iface)[:220])

    # Ф3.1 - extraction covers the remaining aspects (access/deployment/quality/
    # process/behavior) and every produced node is anchored per the metamodel.
    aspect_files = [
        {"path": "security.py",
         "content": "ROLE_ADMIN = 'admin'\nPOLICY_STRICT = {}\n\ndef require_permission(user):\n    return True\n"},
        {"path": "Dockerfile", "content": "FROM python:3.12-slim\nVOLUME /agent-data\n"},
        {"path": "constraints.py", "content": "MAX_CHARS = 400000\nTIMEOUT = 180\n"},
        {"path": "flow.py", "content": "def process_run(job):\n    return job\n"},
        {"path": "events.py", "content": "def handle():\n    emit('status', 'ok')\n"},
    ]
    st, exa = req("POST", "/api/extract", {"files": aspect_files, "graph": anchor_graph})
    extra_nodes = exa.get("nodes") or []
    atypes = {n["type"] for n in extra_nodes}
    check("Ф3.1 extraction covers all aspects",
          st == 200 and {"Role", "Policy", "Permission", "Node", "Runtime", "InfraResource",
                         "Constraint", "Process", "Event"} <= atypes, str(sorted(atypes)))
    merged = {"nodes": anchor_graph["nodes"] + extra_nodes, "edges": exa.get("edges") or []}
    st, v = req("POST", "/api/validate", {"graph": merged})
    check("Ф3.1 extracted aspect nodes are anchored validly",
          st == 200 and v["validation"]["ok"] is True,
          str((v.get("validation") or {}).get("errors")[:4]))

    # Ф3.1 - a cyclic `parent` chain must not hang extraction (regression):
    # POST /api/extract passes the client graph in unvalidated.
    cyclic = {"nodes": [
        {"id": "system://app", "type": "System", "parent": None, "evidence": []},
        {"id": "component://app/a", "type": "Component", "parent": "component://app/b",
         "evidence": ["pkg/mod.py"]},
        {"id": "component://app/b", "type": "Component", "parent": "component://app/a",
         "evidence": []},
    ], "edges": []}
    try:
        st, exc2 = req("POST", "/api/extract",
                       {"files": [{"path": "pkg/mod.py", "content": "ROLE_ADMIN = 'x'\n"}],
                        "graph": cyclic}, timeout=15)
        cyc_ok = st == 200
    except Exception:
        cyc_ok, st = False, 0
    check("Ф3.1 extraction tolerates a cyclic parent chain", cyc_ok, f"status={st} (hang/timeout)")

    # Ф3.1 - elements that cannot be anchored are reported, not silently dropped.
    st, exd = req("POST", "/api/extract",
                  {"files": [{"path": "pkg/mod.py", "content": "def task_x():\n    return 1\n"}],
                   "graph": anchor_graph})
    check("Ф3.1 extraction reports unanchored elements",
          st == 200 and any(d.get("type") == "Task" for d in (exd.get("dropped") or [])),
          str(exd.get("dropped"))[:200])

    # Ф3.1 - augment_graph must not delete pre-existing graph data.
    from backend.extract import augment_graph
    base_g = {"nodes": [
        {"id": "system://s", "type": "System", "parent": None},
        {"id": "component://s/a", "type": "Component", "parent": "system://s"},
        {"id": "component://s/b", "type": "Component", "parent": "system://s"},
    ], "edges": [{"source": "component://s/a", "target": "component://s/b", "type": "depends_on"},
                 {"source": "component://s/a", "target": "component://ghost", "type": "calls"}]}
    merged_g, _report = augment_graph(base_g, [])
    check("Ф3.1 augment preserves pre-existing edges",
          any(e.get("target") == "component://ghost" for e in merged_g["edges"]),
          f"edges={len(merged_g['edges'])}")

    # Ф3.1 - the extractor's hardcoded aspect tables must stay coupled to the
    # metamodel: every node type must exist and every attach edge must be an
    # edge type its aspect sanctions (otherwise the merged graph is rejected).
    from backend import extract as _extract
    from backend.metamodel import ASPECTS as _ASPECTS, NODE_TYPES as _NODE_TYPES
    type_aspect = {t: a for a, spec in _ASPECTS.items() for t in spec["node_types"]}
    bad_edge = [(t, e) for t, e in _extract._ASPECT_EDGE.items()
                if e not in _ASPECTS[type_aspect.get(t, "structure")]["edge_types"]]
    bad_type = [t for t in list(_extract._ASPECT_EDGE) + list(_extract._ID_PREFIX) + list(_extract._RANK)
                if t not in _NODE_TYPES]
    check("Ф3.1 extraction tables match the metamodel", not bad_edge and not bad_type,
          f"bad_edge={bad_edge} bad_type={bad_type}")

    # Ф3.1 - extraction runs on the collected sources, not the compressed
    # context: a tiny context budget must not silently drop aspect elements.
    tmp_repo = pathlib.Path(tempfile.mkdtemp(prefix="archide-extract-"))
    padding = "\n".join("# padding line %d" % i for i in range(300))
    (tmp_repo / "svc.py").write_text(padding + "\n\ndef handle():\n    emit('status', 'ok')\n")
    put_config({"llm": {"mode": "mock"}, "agent": {"runner": "local"},
                "context": {"compare_docs": False, "extract_aspects": True,
                            "max_chars": 300, "compress_at": 0.05, "strategy": "truncate"}})
    try:
        snap_c, _ = run_and_wait(str(tmp_repo), "builtin")
        ctypes = {n["type"] for n in (snap_c.get("graph") or {}).get("nodes", [])}
        check("Ф3.1 extraction survives a tiny context budget", "Event" in ctypes, str(sorted(ctypes)))
    finally:
        shutil.rmtree(tmp_repo, ignore_errors=True)
    put_config({"context": {"max_chars": 20000, "compress_at": 0.8, "strategy": "extract"}})

    # Ф3.4 - the local runner must hand the agent the formal validator, so the
    # repair loop catches cross-aspect violations the weak local check misses.
    # A stub LLM returns a graph that is locally valid but formally invalid
    # (`reads` between two components): the agent must surface the formal error.
    stub_graph = {"nodes": [
        {"id": "system://s", "type": "System", "name": "s", "parent": None},
        {"id": "component://s/a", "type": "Component", "name": "a", "parent": "system://s"},
        {"id": "component://s/b", "type": "Component", "name": "b", "parent": "system://s"},
    ], "edges": [{"source": "component://s/a", "target": "component://s/b", "type": "reads"}]}

    class _StubLLM(http.server.BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            body = json.dumps({"choices": [{"message": {"role": "assistant",
                        "content": json.dumps(stub_graph)}}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):  # noqa: D401 - silence the stub
            return

    stub_srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _StubLLM)
    threading.Thread(target=stub_srv.serve_forever, daemon=True).start()
    put_config({"llm": {"base_url": f"http://127.0.0.1:{stub_srv.server_address[1]}/v1",
                        "api_key": "", "model": "stub", "mode": "live", "timeout": 30},
                "agent": {"runner": "local"},
                "context": {"compare_docs": False, "extract_aspects": False}})
    try:
        snap_s, events_s = run_and_wait(REPO, "builtin", timeout=90)
        formal = [e.get("text", "") for e in events_s if e.get("type") == "error"
                  and "validation (" in (e.get("text") or "") and "reads" in (e.get("text") or "")]
        check("Ф3.4 local runner validates against the formal rules", bool(formal),
              str([e.get("text") for e in events_s if e.get("type") == "error"][:3])[:220])
    finally:
        stub_srv.shutdown()
        stub_srv.server_close()
    put_config({"llm": {"mode": "mock"}, "agent": {"runner": "local"},
                "context": {"compare_docs": False, "extract_aspects": True}})

    # R11/A4 - the agent tool loop runs end-to-end in a real reconstruction:
    # a stub LLM asks for the `list` tool and then answers with the graph.
    class _ToolStubLLM(http.server.BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            try:
                req = json.loads(raw or b"{}")
            except json.JSONDecodeError:
                req = {}
            texts = " ".join(str(m.get("content") or "") for m in (req.get("messages") or []))
            if "Tool `" in texts:
                content = json.dumps({"nodes": [
                    {"id": "system://s", "type": "System", "name": "s", "parent": None,
                     "evidence": ["svc.py"]}], "edges": []})
            else:
                content = json.dumps({"tool": "list", "args": {}})
            body = json.dumps({"choices": [{"message": {"role": "assistant", "content": content}}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):  # noqa: D401
            return

    tool_srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _ToolStubLLM)
    threading.Thread(target=tool_srv.serve_forever, daemon=True).start()
    put_config({"llm": {"base_url": f"http://127.0.0.1:{tool_srv.server_address[1]}/v1",
                        "api_key": "", "model": "stub", "mode": "live", "timeout": 30},
                "agent": {"runner": "local"},
                "context": {"compare_docs": False, "extract_aspects": False,
                            "aspect_passes": False, "reconcile_report": False, "reconcile_fix": False}})
    try:
        snap_tool, events_tool = run_and_wait(REPO, "builtin", timeout=90)
        tool_texts = [e.get("text", "") for e in events_tool]
        check("R11/A4 the agent tool loop runs end-to-end in a real run",
              snap_tool.get("status") == "done" and any("tool `list`" in t for t in tool_texts),
              str([t for t in tool_texts if "tool `" in t][:2])[:200])
    finally:
        tool_srv.shutdown()
        tool_srv.server_close()
    put_config({"llm": {"mode": "mock"}, "agent": {"runner": "local"},
                "context": {"compare_docs": False, "extract_aspects": True}})

    # R11/A5 - design from a description uses the tool harness (`req_extract`)
    design_repo = pathlib.Path(tempfile.mkdtemp(prefix="archide-design-"))
    (design_repo / "00-description.md").write_text("The service must store approvals and expose an API.")

    class _DesignToolStub(http.server.BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            try:
                req = json.loads(raw or b"{}")
            except json.JSONDecodeError:
                req = {}
            texts = " ".join(str(m.get("content") or "") for m in (req.get("messages") or []))
            if "Tool `" in texts:
                content = json.dumps({"nodes": [
                    {"id": "sys://d", "type": "System", "name": "d", "parent": None,
                     "evidence": ["00-description.md"]}], "edges": []})
            else:
                content = json.dumps({"tool": "req_extract", "args": {}})
            body = json.dumps({"choices": [{"message": {"role": "assistant", "content": content}}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):  # noqa: D401
            return

    design_srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _DesignToolStub)
    threading.Thread(target=design_srv.serve_forever, daemon=True).start()
    put_config({"llm": {"base_url": f"http://127.0.0.1:{design_srv.server_address[1]}/v1",
                        "api_key": "", "model": "stub", "mode": "live", "timeout": 30},
                "agent": {"runner": "local"},
                "context": {"compare_docs": False, "design_from_docs": True, "extract_aspects": False,
                            "aspect_passes": False, "reconcile_report": False, "reconcile_fix": False}})
    try:
        snap_dsn, events_dsn = run_and_wait(str(design_repo), "builtin", timeout=90)
        dsn_texts = [e.get("text", "") for e in events_dsn]
        check("R11/A5 a design run uses the tool harness",
              snap_dsn.get("status") == "done" and any("tool `req_extract`" in t for t in dsn_texts),
              str([t for t in dsn_texts if "tool `" in t][:2])[:200])
    finally:
        design_srv.shutdown()
        design_srv.server_close()
        shutil.rmtree(design_repo, ignore_errors=True)
    put_config({"llm": {"mode": "mock"}, "agent": {"runner": "local"},
                "context": {"compare_docs": False, "extract_aspects": True}})

    # R11/A6 - the scripted provider returns scripted replies in order (unit)
    _script_llm = {"mode": "script", "script": ["a", {"x": 1}]}
    _sr1 = agent_core.call_llm(_script_llm, [])
    _sr2 = agent_core.call_llm(_script_llm, [])
    _sr3 = agent_core.call_llm(_script_llm, [])
    check("R11/A6 the scripted provider returns scripted replies in order",
          _sr1.get("content") == "a" and json.loads(_sr2.get("content")) == {"x": 1}
          and _sr3.get("content") == "", f"{_sr1} {_sr2} {_sr3}")

    # Ф3.5 - sequential, per-aspect reconstruction: a stub LLM answers the base
    # pass with a small structural graph and every aspect pass by echoing the
    # graph back with one new in-aspect node (plus, once, an out-of-aspect node
    # that must be rejected by the merge).
    import re
    from backend.metamodel import ANCHORS as _ANCHORS
    base_stub = {"nodes": [
        {"id": "system://stub", "type": "System", "name": "stub", "parent": None},
        {"id": "container://stub/svc", "type": "Container", "name": "svc", "parent": "system://stub"},
        {"id": "component://stub/core", "type": "Component", "name": "core", "parent": "container://stub/svc"},
    ], "edges": []}
    aspect_types = {"data": "DataEntity", "interface": "Interface", "behavior": "StateMachine",
                    "process": "Process", "deployment": "Node", "access": "Role",
                    "quality": "Constraint"}
    aspect_edges = {"data": "writes", "interface": "exposes", "behavior": "owns", "process": "owns",
                    "deployment": "anchored_to", "access": "owns", "quality": "anchored_to"}

    class _AspectStub(http.server.BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            try:
                body = json.loads(raw or b"{}")
            except json.JSONDecodeError:
                body = {}
            messages = body.get("messages") or []
            # a continuous session keeps the whole history: answer the LATEST
            # user message (older ones may still contain their own GRAPH block)
            content = str((messages[-1] or {}).get("content") or "") if messages else ""
            found = re.search(r"<<<GRAPH\n(.*?)\nGRAPH>>>", content, re.S)
            if not found:
                graph = json.loads(json.dumps(base_stub))
            else:
                graph = json.loads(found.group(1))
                aspect = (re.search(r"`(\w+)` aspect", content) or [None, ""])[1]
                node_type = aspect_types.get(aspect)
                if node_type:
                    existing = graph.get("nodes") or []
                    allowed = _ANCHORS.get(node_type) or set()
                    candidates = [n["id"] for n in existing if not allowed or n.get("type") in allowed]
                    parent = candidates[0] if candidates else None
                    new_id = f"{node_type.lower()}://stub/{aspect}-1"
                    if parent and not any(n.get("id") == new_id for n in existing):
                        graph["nodes"].append({"id": new_id, "type": node_type,
                                               "name": f"{aspect}-1", "parent": parent})
                        graph.setdefault("edges", []).append({
                            "source": parent, "target": new_id, "type": aspect_edges.get(aspect, "owns")})
                    if aspect == "quality":   # deliberately out of aspect -> must be dropped
                        graph["nodes"].append({"id": "actor://stub/intruder", "type": "Actor",
                                               "name": "intruder", "parent": "system://stub"})
            payload = json.dumps({"choices": [{"message": {"role": "assistant",
                        "content": json.dumps(graph)}}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args):  # noqa: D401
            return

    aspect_srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _AspectStub)
    threading.Thread(target=aspect_srv.serve_forever, daemon=True).start()
    put_config({"llm": {"base_url": f"http://127.0.0.1:{aspect_srv.server_address[1]}/v1",
                        "api_key": "", "model": "stub", "mode": "live", "timeout": 30},
                "agent": {"runner": "local"},
                "context": {"compare_docs": False, "extract_aspects": False, "aspect_passes": True,
                            "aspect_list": ["data", "interface", "behavior", "quality"]}})
    try:
        snap_as, events_as = run_and_wait(REPO, "builtin", timeout=120)
        texts = [e.get("text", "") for e in events_as]
        passes = [t for t in texts if t.startswith("aspect `")]
        gtypes = {n["type"] for n in (snap_as.get("graph") or {}).get("nodes", [])}
        ids = {n["id"] for n in (snap_as.get("graph") or {}).get("nodes", [])}
        check("Ф3.5 aspects are reconstructed in sequential passes",
              len(passes) >= 4 and {"DataEntity", "Interface", "StateMachine", "Constraint"} <= gtypes,
              f"passes={passes[:4]} types={sorted(gtypes)}")
        check("Ф3.5 an out-of-aspect node is rejected by the merge",
              "actor://stub/intruder" not in ids and any("skipped" in t for t in texts),
              str([t for t in texts if "skipped" in t][:2]))
    finally:
        aspect_srv.shutdown()
        aspect_srv.server_close()
    put_config({"llm": {"mode": "mock"}, "agent": {"runner": "local"},
                "context": {"compare_docs": False, "extract_aspects": True, "aspect_passes": True,
                            "aspect_list": ["data", "interface", "behavior", "process",
                                            "deployment", "access", "quality"]}})

    # R11/A4/H2 - the parallel path is scope-aware: one subagent per (aspect, scope)
    par_srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _AspectStub)
    threading.Thread(target=par_srv.serve_forever, daemon=True).start()
    put_config({"llm": {"base_url": f"http://127.0.0.1:{par_srv.server_address[1]}/v1",
                        "api_key": "", "model": "stub", "mode": "live", "timeout": 30},
                "agent": {"runner": "local"},
                "context": {"compare_docs": False, "extract_aspects": False, "aspect_passes": True,
                            "aspect_parallel": True, "aspect_list": ["data", "interface"]}})
    try:
        snap_pp, _ = run_and_wait(REPO, "builtin", timeout=120)
        pptypes = {n["type"] for n in (snap_pp.get("graph") or {}).get("nodes", [])}
        check("R11/A4/H2 parallel scoped aspect subagents add their aspects",
              "DataEntity" in pptypes and "Interface" in pptypes, str(sorted(pptypes)))
    finally:
        par_srv.shutdown()
        par_srv.server_close()
    put_config({"context": {"aspect_parallel": False}})

    # Ф3.10 - one sandbox container serves the whole run: with aspect passes on,
    # the base pass and every aspect pass are requests in the SAME session, so
    # `docker run` happens once per run (the repo is uploaded once too).
    argv_path = pathlib.Path(STUB_STATE) / "argv.log"
    session_srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _AspectStub)
    threading.Thread(target=session_srv.serve_forever, daemon=True).start()
    if argv_path.exists():
        argv_path.unlink()
    put_config({"llm": {"base_url": f"http://127.0.0.1:{session_srv.server_address[1]}/v1",
                        "api_key": "", "model": "stub", "mode": "live", "timeout": 60},
                "agent": {"runner": "docker"},
                "context": {"compare_docs": False, "extract_aspects": False, "aspect_passes": True,
                            "aspect_list": ["data"]}})
    try:
        snap_dk, events_dk = run_and_wait(REPO, "builtin", timeout=180)
        argv = argv_path.read_text() if argv_path.exists() else ""
        runs = [line for line in argv.splitlines() if " run -d " in line]
        dk_texts = [e.get("text", "") for e in events_dk]
        dk_types = {n["type"] for n in (snap_dk.get("graph") or {}).get("nodes", [])}
        check("Ф3.10 a single container is started for the whole run",
              len(runs) == 1, f"docker run x{len(runs)}")
        check("Ф3.10 base and aspect passes share one agent session",
              any(t.startswith("aspect `data`") for t in dk_texts) and "DataEntity" in dk_types,
              f"types={sorted(dk_types)}")
    finally:
        session_srv.shutdown()
        session_srv.server_close()
    put_config({"agent": {"runner": "local"}, "llm": {"mode": "mock"},
                "context": {"compare_docs": False, "extract_aspects": True, "aspect_passes": True,
                            "aspect_list": ["data", "interface", "behavior", "process",
                                            "deployment", "access", "quality"]}})

    # Ф3.10 - local continuous session: the sources are sent once and every later
    # pass is a short message in the SAME conversation (no re-send of the repo).
    requests_log = pathlib.Path(STUB_STATE) / "llm-requests.jsonl"

    class _SessionStub(http.server.BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            try:
                body = json.loads(raw or b"{}")
            except json.JSONDecodeError:
                body = {}
            messages = body.get("messages") or []
            with requests_log.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(messages, ensure_ascii=False) + "\n")
            content = str((messages[-1] or {}).get("content") or "") if messages else ""
            found = re.search(r"<<<GRAPH\n(.*?)\nGRAPH>>>", content, re.S)
            if not found:
                graph = json.loads(json.dumps(base_stub))
            else:
                graph = json.loads(found.group(1))
                if not any(n.get("id") == "data://stub/session-1" for n in (graph.get("nodes") or [])):
                    graph.setdefault("nodes", []).append(
                        {"id": "data://stub/session-1", "type": "DataEntity",
                         "name": "session-1", "parent": "container://stub/svc"})
            payload = json.dumps({"choices": [{"message": {"role": "assistant",
                        "content": json.dumps(graph)}}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args):  # noqa: D401
            return

    session_stub = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _SessionStub)
    threading.Thread(target=session_stub.serve_forever, daemon=True).start()
    requests_log.unlink(missing_ok=True)
    put_config({"llm": {"base_url": f"http://127.0.0.1:{session_stub.server_address[1]}/v1",
                        "api_key": "", "model": "stub", "mode": "live", "timeout": 60},
                "agent": {"runner": "local"},
                "context": {"compare_docs": False, "extract_aspects": False, "aspect_passes": True,
                            "aspect_list": ["data"]}})
    try:
        snap_sess, _ = run_and_wait(REPO, "builtin", timeout=90)
        calls = [json.loads(line) for line in requests_log.read_text().splitlines() if line.strip()]
        first_last = calls[0][-1]["content"] if calls and calls[0] else ""
        second = calls[1] if len(calls) > 1 else []
        second_last = second[-1]["content"] if second else ""
        gtypes = {n["type"] for n in (snap_sess.get("graph") or {}).get("nodes", [])}
        check("Ф3.10 the local session sends the sources once",
              len(calls) >= 2 and len(second_last) < len(first_last) * 0.9,
              f"calls={len(calls)} first={len(first_last)} second={len(second_last)}")
        check("Ф3.10 later passes continue the same conversation",
              len(second) >= 2 and "`data` aspect" in second_last and "DataEntity" in gtypes,
              f"second_messages={len(second)} types={sorted(gtypes)}")
    finally:
        session_stub.shutdown()
        session_stub.server_close()
    put_config({"llm": {"mode": "mock"}})

    # Ф3.6 - context per aspect: only the relevant sources and the relevant part
    # of the graph are sent to each aspect pass.
    req_log = pathlib.Path(STUB_STATE) / "aspect-ctx.jsonl"

    class _CtxStub(http.server.BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            try:
                body = json.loads(raw or b"{}")
            except json.JSONDecodeError:
                body = {}
            messages = body.get("messages") or []
            with req_log.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(messages, ensure_ascii=False) + "\n")
            content = str((messages[-1] or {}).get("content") or "") if messages else ""
            found = re.search(r"<<<GRAPH\n(.*?)\nGRAPH>>>", content, re.S)
            if not found:
                graph = json.loads(json.dumps(base_stub))
            else:
                graph = json.loads(found.group(1))
                aspect = (re.search(r"`(\w+)` aspect", content) or [None, ""])[1]
                node_type = aspect_types.get(aspect)
                if node_type:
                    existing = graph.get("nodes") or []
                    allowed = _ANCHORS.get(node_type) or set()
                    parents = [n["id"] for n in existing if not allowed or n.get("type") in allowed]
                    node_id = f"{node_type.lower()}://stub/{aspect}-1"
                    if parents and not any(n.get("id") == node_id for n in existing):
                        graph["nodes"].append({"id": node_id, "type": node_type,
                                               "name": f"{aspect}-1", "parent": parents[0]})
                        graph.setdefault("edges", []).append({
                            "source": parents[0], "target": node_id,
                            "type": aspect_edges.get(aspect, "owns")})
            payload = json.dumps({"choices": [{"message": {"role": "assistant",
                        "content": json.dumps(graph)}}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args):  # noqa: D401
            return

    ctx_srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _CtxStub)
    threading.Thread(target=ctx_srv.serve_forever, daemon=True).start()
    ctx_url = f"http://127.0.0.1:{ctx_srv.server_address[1]}/v1"

    def _ctx_run(repo, aspect_list, runner_mode):
        req_log.unlink(missing_ok=True)
        put_config({"llm": {"base_url": ctx_url, "api_key": "", "model": "stub", "mode": "live",
                            "timeout": 60},
                    "agent": {"runner": runner_mode},
                    "context": {"compare_docs": False, "extract_aspects": False, "aspect_passes": True,
                                "aspect_list": aspect_list, "max_chars": 20000,
                                "reconcile_fix": False, "reconcile_report": False}})
        snap, _ = run_and_wait(repo, "builtin", timeout=120)
        calls = [json.loads(line) for line in req_log.read_text().splitlines() if line.strip()]
        return snap, calls

    try:
        ctx_repo = pathlib.Path(tempfile.mkdtemp(prefix="archide-ctx-"))
        (ctx_repo / "states.py").write_text(
            "class OrderState(enum.Enum):\n    IDLE = 'idle'\n\ndef emit(status):\n    return status\n")
        (ctx_repo / "other.py").write_text(
            "ZZZ_IRRELEVANT_MARKER = 1\n\ndef plain():\n    return 1\n")
        _, calls = _ctx_run(str(ctx_repo), ["behavior"], "local")
        last = calls[-1][-1]["content"] if calls and calls[-1] else ""
        check("Ф3.6 aspect pass gets only the relevant sources",
              "### FILE: states.py" in last and "ZZZ_IRRELEVANT_MARKER" not in last,
              f"calls={len(calls)} last_tail={last[-120:]!r}")
        shutil.rmtree(ctx_repo, ignore_errors=True)

        _, calls = _ctx_run(REPO, ["interface", "data"], "local")
        last = calls[-1][-1]["content"] if calls and calls[-1] else ""
        check("Ф3.6 aspect graph summary keeps anchors and own elements only",
              "container://stub/svc" in last and "interface://stub/interface-1" not in last,
              f"calls={len(calls)}")

        _, calls = _ctx_run(REPO, ["data"], "docker")
        first_last = calls[0][-1]["content"] if calls else ""
        second_last = calls[1][-1]["content"] if len(calls) > 1 else ""
        check("Ф3.6 the docker session does not re-send the sources",
              len(calls) >= 2 and len(second_last) < len(first_last) * 0.9,
              f"calls={len(calls)} first={len(first_last)} second={len(second_last)}")
    finally:
        ctx_srv.shutdown()
        ctx_srv.server_close()
    put_config({"agent": {"runner": "local"}, "llm": {"mode": "mock"}})

    # Ф3.7 - robustness: resume from a saved model, skip aspects the graph
    # already carries, and cap how much one pass may add.
    robust_cfg = {"nodes_per_aspect": 1}

    class _RobustStub(http.server.BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            try:
                body = json.loads(raw or b"{}")
            except json.JSONDecodeError:
                body = {}
            messages = body.get("messages") or []
            content = str((messages[-1] or {}).get("content") or "") if messages else ""
            found = re.search(r"<<<GRAPH\n(.*?)\nGRAPH>>>", content, re.S)
            if not found:
                graph = json.loads(json.dumps(base_stub))
            else:
                graph = json.loads(found.group(1))
                aspect = (re.search(r"`(\w+)` aspect", content) or [None, ""])[1]
                node_type = aspect_types.get(aspect)
                if node_type:
                    allowed = _ANCHORS.get(node_type) or set()
                    parents = [n["id"] for n in (graph.get("nodes") or [])
                               if not allowed or n.get("type") in allowed]
                    for i in range(robust_cfg["nodes_per_aspect"]):
                        node_id = f"{node_type.lower()}://stub/{aspect}-{i + 1}"
                        if not parents or any(n.get("id") == node_id for n in graph.get("nodes") or []):
                            continue
                        graph["nodes"].append({"id": node_id, "type": node_type,
                                               "name": f"{aspect}-{i + 1}", "parent": parents[0]})
            payload = json.dumps({"choices": [{"message": {"role": "assistant",
                        "content": json.dumps(graph)}}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args):  # noqa: D401
            return

    robust_srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _RobustStub)
    threading.Thread(target=robust_srv.serve_forever, daemon=True).start()
    put_config({"llm": {"base_url": f"http://127.0.0.1:{robust_srv.server_address[1]}/v1",
                        "api_key": "", "model": "stub", "mode": "live", "timeout": 60},
                "agent": {"runner": "local"},
                "context": {"compare_docs": False, "extract_aspects": False, "aspect_passes": True,
                            "aspect_list": ["data", "interface"], "aspect_skip_existing": True,
                            "aspect_max_nodes": 0}})
    try:
        snap_r1, events_r1 = run_and_wait(REPO, "builtin", timeout=90)
        types_r1 = {n["type"] for n in (snap_r1.get("graph") or {}).get("nodes", [])}
        model_name = "sample_repo"
        snap_r2, events_r2 = run_and_wait(REPO, "builtin", timeout=90,
                                          options={"model": model_name, "aspect_list": ["data", "behavior"]})
        text_r2 = [e.get("text", "") for e in events_r2]
        nodes_r2 = {n["id"] for n in (snap_r2.get("graph") or {}).get("nodes", [])}
        types_r2 = {n["type"] for n in (snap_r2.get("graph") or {}).get("nodes", [])}
        check("Ф3.7 a run resumes from a saved model",
              any("resuming from the saved model" in t for t in text_r2)
              and "DataEntity" in types_r1 and "DataEntity" in types_r2 and "StateMachine" in types_r2,
              f"first={sorted(types_r1)} resumed={sorted(types_r2)}")
        check("Ф3.7 an aspect the graph already carries is skipped",
              any("already covered" in t and "data" in t for t in text_r2),
              str([t for t in text_r2 if "already covered" in t][:2]))
        robust_cfg["nodes_per_aspect"] = 4
        put_config({"context": {"aspect_skip_existing": True, "aspect_max_nodes": 2,
                                "aspect_list": ["quality"]}})
        snap_r3, events_r3 = run_and_wait(REPO, "builtin", timeout=90,
                                          options={"model": model_name, "aspect_list": ["quality"]})
        text_r3 = [e.get("text", "") for e in events_r3]
        quality_nodes = [n for n in (snap_r3.get("graph") or {}).get("nodes", [])
                         if n["type"] in ("Constraint", "NFR", "SLO")]
        check("Ф3.7 an oversized aspect addition is capped",
              any("growth cap" in t for t in text_r3) and len(quality_nodes) == 2,
              f"quality={len(quality_nodes)} events={[t for t in text_r3 if 'growth cap' in t][:1]}")
    finally:
        robust_srv.shutdown()
        robust_srv.server_close()
    robust_cfg["nodes_per_aspect"] = 1
    put_config({"context": {"aspect_skip_existing": True, "aspect_max_nodes": 80,
                            "aspect_list": ["data", "interface", "behavior", "process",
                                            "deployment", "access", "quality"]}})

    # Ф3.8 - per-aspect quality metrics in the evaluation harness
    eval_graph = {"nodes": [
        {"id": "system://ev", "type": "System", "parent": None, "evidence": ["a"]},
        {"id": "sm://ev/flow", "type": "StateMachine", "parent": "system://ev", "evidence": []},
        {"id": "state://ev/idle", "type": "State", "parent": "sm://ev/flow", "evidence": ["a"]},
        {"id": "process://ev/p", "type": "Process", "parent": "system://ev", "evidence": ["a"]},
        {"id": "activity://ev/s1", "type": "Activity", "parent": "process://ev/p", "evidence": ["a"]},
    ], "edges": [{"source": "process://ev/p", "target": "activity://ev/s1", "type": "owns"}]}
    st, ev = req("POST", "/api/eval", {"graph": eval_graph})
    ev_metrics = (ev.get("metrics") or {})
    ev_aspects = ev_metrics.get("aspects") or {}
    behavior = ev_aspects.get("behavior") or {}
    process = ev_aspects.get("process") or {}
    check("Ф3.8 per-aspect metrics are reported",
          st == 200 and behavior.get("elements") == 2 and behavior.get("orphans") == 2
          and behavior.get("without_evidence") == 1 and process.get("elements") == 2,
          f"behavior={behavior} process={process}")
    check("Ф3.8 aspect coverage summary is reported",
          "behavior" in (ev_metrics.get("aspect_summary") or {}).get("covered", [])
          and "deployment" in (ev_metrics.get("aspect_summary") or {}).get("empty", []),
          str(ev_metrics.get("aspect_summary"))[:160])

    # Ф3.9 - reconciliation report after a run (orphans / missing evidence)
    put_config({"llm": {"mode": "mock"}, "agent": {"runner": "local"},
                "context": {"compare_docs": False, "extract_aspects": True,
                            "reconcile_report": True, "aspect_passes": False}})
    snap_rec, events_rec = run_and_wait(REPO, "builtin", timeout=90)
    rec_texts = [e.get("text", "") for e in events_rec]
    check("Ф3.9 a reconciliation report is emitted for each run",
          any(t.startswith("reconciliation:") for t in rec_texts),
          str([t for t in rec_texts if t.startswith("reconciliation:")][:1])[:200])

    # Ф3.9 (correction) - the agent fills in evidence/relationships; the merge is
    # safe: elements can be enriched but never removed or added.
    reconcile_cfg = {"drop_node": None}

    class _ReconcileStub(http.server.BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            try:
                body = json.loads(raw or b"{}")
            except json.JSONDecodeError:
                body = {}
            messages = body.get("messages") or []
            content = str((messages[-1] or {}).get("content") or "") if messages else ""
            if "## Reconciliation" in content:
                found = re.search(r"<<<GRAPH\n(.*?)\nGRAPH>>>", content, re.S)
                graph = json.loads(found.group(1)) if found else json.loads(json.dumps(base_stub))
                graph.setdefault("nodes", [])
                graph.setdefault("edges", [])
                if reconcile_cfg["drop_node"]:
                    graph["nodes"] = [n for n in graph["nodes"] if n.get("id") != reconcile_cfg["drop_node"]]
                for node in graph["nodes"]:
                    if not node.get("evidence"):
                        node["evidence"] = ["reconciled.py"]
                        break
                ids = [n["id"] for n in graph["nodes"]]
                if len(ids) >= 2:
                    graph["edges"].append({"source": ids[0], "target": ids[1], "type": "depends_on"})
                graph["nodes"].append({"id": "component://stub/extra", "type": "Component",
                                       "name": "extra", "parent": ids[0] if ids else "system://stub"})
            else:
                graph = json.loads(json.dumps(base_stub))
            payload = json.dumps({"choices": [{"message": {"role": "assistant",
                        "content": json.dumps(graph)}}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args):  # noqa: D401
            return

    recon_srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _ReconcileStub)
    threading.Thread(target=recon_srv.serve_forever, daemon=True).start()
    put_config({"llm": {"base_url": f"http://127.0.0.1:{recon_srv.server_address[1]}/v1",
                        "api_key": "", "model": "stub", "mode": "live", "timeout": 60},
                "agent": {"runner": "local"},
                "context": {"compare_docs": False, "extract_aspects": False, "aspect_passes": False,
                            "reconcile_fix": True, "reconcile_report": True}})
    try:
        snap_fx, events_fx = run_and_wait(REPO, "builtin", timeout=90)
        fx_graph = snap_fx.get("graph") or {}
        fx_nodes = {n["id"]: n for n in fx_graph.get("nodes") or []}
        fx_text = [e.get("text", "") for e in events_fx]
        check("Ф3.9 the agent fills in missing evidence and relationships",
              any("reconciliation fix: +" in t for t in fx_text)
              and any(n.get("evidence") == ["reconciled.py"] for n in fx_nodes.values())
              and any(e.get("type") == "depends_on" for e in fx_graph.get("edges") or []),
              str([t for t in fx_text if "reconciliation fix" in t][:2])[:200])
        reconcile_cfg["drop_node"] = "component://stub/core"
        snap_fx2, events_fx2 = run_and_wait(REPO, "builtin", timeout=90)
        ids2 = {n["id"] for n in (snap_fx2.get("graph") or {}).get("nodes", [])}
        fx_text2 = [e.get("text", "") for e in events_fx2]
        check("Ф3.9 a correction cannot remove or add elements",
              "component://stub/core" in ids2 and "component://stub/extra" not in ids2
              and any("ignored" in t for t in fx_text2),
              f"ids={sorted(ids2)}")
    finally:
        recon_srv.shutdown()
        recon_srv.server_close()
    reconcile_cfg["drop_node"] = None
    put_config({"llm": {"mode": "mock"}, "agent": {"runner": "local"},
                "context": {"compare_docs": False, "extract_aspects": True}})

    # Ф2.14 - the aspect prompt asks for the fields the notations need
    from backend.prompt import build_aspect_prompt as _aspect_prompt
    behavior_prompt = _aspect_prompt("r", "behavior", ["StateMachine"], ["owns"],
                                    {"StateMachine": ["Component"]}, '{"nodes": [], "edges": []}')
    process_prompt = _aspect_prompt("r", "process", ["Process", "Task"], ["owns"],
                                    {"Process": ["Container"]}, '{"nodes": [], "edges": []}')
    data_prompt = _aspect_prompt("r", "data", ["DataEntity"], ["flows_to"],
                                {"DataEntity": ["Container"]}, '{"nodes": [], "edges": []}')
    # Ф8.3b - precise acceptance: evidence-based matching, scoped verdict,
    # requirement coverage
    target_b = {"nodes": [
        {"id": "system://acc", "type": "System", "name": "acc", "parent": None},
        {"id": "component://acc/api", "type": "Component", "name": "API", "parent": "system://acc",
         "evidence": ["docs/api.md"]},
        {"id": "component://acc/other", "type": "Component", "name": "Other", "parent": "system://acc",
         "evidence": ["docs/other.md"]},
        {"id": "requirement://acc/r1", "type": "Requirement", "name": "R1", "parent": "system://acc"},
    ], "edges": [{"source": "component://acc/api", "target": "requirement://acc/r1", "type": "satisfies"}]}
    result_b = {"nodes": [
        {"id": "component://impl/api-impl", "type": "Component", "name": "ApiImpl",
         "evidence": ["src/api.py", "docs/api.md"]},
        {"id": "system://impl", "type": "System", "name": "acc", "parent": None},
    ], "edges": []}
    st_d2, d2 = req("POST", "/api/graphdiff", {"target": target_b, "result": result_b})
    check("Ф8.3b the diff matches by evidence and reports how",
          st_d2 == 200 and d2["matched_by"]["evidence"] >= 1, str(d2.get("matched_by")))

    st_d3, d3 = req("POST", "/api/graphdiff",
                    {"target": target_b, "result": result_b, "scope": "component://acc/api"})
    check("Ф8.3b out-of-scope elements do not block acceptance",
          st_d3 == 200 and d3["summary"]["missing"] >= 1
          and d3["summary"]["missing_in_scope"] == 0 and d3["verdict"] == "ok",
          f"missing={d3['summary']['missing']} in_scope={d3['summary']['missing_in_scope']} "
          f"verdict={d3['verdict']}")

    result_noreq = {"nodes": [{"id": "system://impl", "type": "System", "name": "acc", "parent": None}],
                    "edges": []}
    st_d4, d4 = req("POST", "/api/graphdiff", {"target": target_b, "result": result_noreq})
    check("Ф8.3b the verdict reports requirement coverage",
          st_d4 == 200 and d4["requirements"]["total"] == 1 and d4["requirements"]["covered"] == 0
          and d4["requirements"]["uncovered"] == ["requirement://acc/r1"] and d4["verdict"] == "gaps",
          str(d4.get("requirements")))

    # Ф10.1 - a project owns the model, its runs and the agent chat
    st_pj, pj = req("POST", "/api/projects", {"name": "proj-one", "repo": "https://example.invalid/repo.git"})
    project_id = (pj.get("project") or {}).get("id")
    check("Ф10.1 a project can be created", st_pj == 200 and project_id == "proj-one", str(pj)[:160])

    put_config({"llm": {"mode": "mock"}, "agent": {"runner": "local"},
                "context": {"compare_docs": False, "extract_aspects": False}})
    run_and_wait(REPO, "builtin", timeout=90, options={"project": project_id})
    _, opened = req("POST", f"/api/projects/{project_id}/open")
    check("Ф10.1 the run's model is attached to the project",
          opened.get("model") == "sample_repo" and (opened.get("graph") or {}).get("nodes"),
          f"model={opened.get('model')}")

    req("POST", f"/api/projects/{project_id}/chat", {"role": "user", "text": "привет"})
    req("POST", f"/api/projects/{project_id}/chat", {"role": "agent", "text": "готов"})
    _, again = req("POST", f"/api/projects/{project_id}/open")
    chat = again.get("chat") or []
    check("Ф10.1 the project keeps the agent chat",
          len(chat) == 2 and chat[0].get("text") == "привет" and chat[1].get("role") == "agent",
          str(chat)[:160])

    st_list, listing = req("GET", "/api/projects")
    summaries = listing.get("projects") or []
    check("Ф10.1 existing models are migrated into projects",
          st_list == 200 and any(p.get("id") == project_id for p in summaries)
          and any(p.get("model") == "sample_repo" for p in summaries)
          and all(p.get("id") for p in summaries),
          str(sorted(p.get("id") for p in summaries))[:200])

    req("PUT", "/api/models/proj-b", {"graph": {"nodes": [
        {"id": "system://pb", "type": "System", "name": "pb", "parent": None, "evidence": ["a"]}], "edges": []}})
    _, opened_b = req("POST", "/api/projects/proj-b/open")
    nodes_b = (opened_b.get("graph") or {}).get("nodes") or []
    check("Ф10.1 switching projects returns their own graphs",
          nodes_b and nodes_b[0].get("id") == "system://pb", str(nodes_b)[:140])

    # Ф8.1 - one handoff archive: work package + artifacts + markers + manifest
    seed_ho = {"nodes": [
        {"id": "system://ho", "type": "System", "name": "ho", "parent": None, "evidence": ["a"]},
        {"id": "container://ho/c", "type": "Container", "name": "ctr", "parent": "system://ho", "evidence": ["a"]},
        {"id": "component://ho/api", "type": "Component", "name": "API", "parent": "container://ho/c", "evidence": ["a"]},
        {"id": "iface://ho/api", "type": "Interface", "name": "API", "parent": "component://ho/api", "evidence": ["a"]},
        {"id": "operation://ho/api/run", "type": "Operation", "name": "run", "parent": "iface://ho/api", "evidence": ["a"]},
        {"id": "data://ho/Order", "type": "DataEntity", "name": "Order", "parent": "container://ho/c", "evidence": ["a"]},
        {"id": "attribute://ho/Order/id", "type": "Attribute", "name": "id", "parent": "data://ho/Order", "evidence": ["a"]},
    ], "edges": [{"source": "component://ho/api", "target": "iface://ho/api", "type": "exposes"}]}
    req("PUT", "/api/models/ho", {"graph": seed_ho})

    def _handoff():
        request = urllib.request.Request(BASE + "/api/models/ho/handoff", data=b"{}", method="POST")
        request.add_header("Content-Type", "application/json")
        with _opener.open(request, timeout=60) as resp:
            return resp.status, resp.headers.get("Content-Disposition", ""), resp.read()

    st_ho, disp, blob = _handoff()
    import io as _io
    import tarfile as _tarfile
    members = {}
    with _tarfile.open(fileobj=_io.BytesIO(blob), mode="r:gz") as tar:
        for member in tar.getmembers():
            members[member.name] = tar.extractfile(member).read().decode("utf-8", "ignore") if member.isfile() else ""
    manifest = json.loads(members.get("manifest.json") or "{}")
    package = json.loads(members.get("workpackage.json") or "{}")
    trace = json.loads(members.get("markers.json") or "{}")
    check("Ф8.1 the handoff archive carries the package, artifacts, markers and instructions",
          st_ho == 200 and "handoff.tar.gz" in disp
          and {"manifest.json", "workpackage.json", "markers.json", "README.md"} <= set(members)
          and any(name.startswith("artifacts/") for name in members)
          and manifest.get("model") == "ho" and manifest.get("hash")
          and len(package.get("criteria") or []) >= 1 and (trace.get("markers") or [])
          and manifest.get("markers_verified") is True,
          f"status={st_ho} members={sorted(members)[:8]} manifest={manifest}")
    # Ф5.3 (regression) - the marker key must be stable, otherwise markers signed
    # in one call cannot be verified later
    from backend import config as _cfg_mod, generate as _gen_mod, markers as _markers_mod
    ho_graph = {"nodes": [
        {"id": "system://mk", "type": "System", "name": "mk", "parent": None, "evidence": ["a"]},
        {"id": "container://mk/c", "type": "Container", "name": "ctr", "parent": "system://mk", "evidence": ["a"]},
    ], "edges": []}
    cfg_a = _cfg_mod.load_config()
    marker = _gen_mod.trace_markers(cfg_a, ho_graph, "system://mk")["markers"][0]
    cfg_b = _cfg_mod.load_config()
    check("Ф5.3 marker keys are stable across calls",
          _markers_mod.verify_trace(cfg_a, marker) and _markers_mod.verify_trace(cfg_b, marker),
          f"same_cfg={_markers_mod.verify_trace(cfg_a, marker)} reloaded={_markers_mod.verify_trace(cfg_b, marker)}")

    st_ho2, _disp2, blob2 = _handoff()
    check("Ф8.1 the handoff archive is deterministic", st_ho2 == 200 and blob2 == blob,
          f"same={blob2 == blob} bytes={len(blob)}")

    # Ф3.11 - a long session must trim its context instead of overflowing the
    # model window (the "ran out of context space" failure seen in real runs)
    ctx_log = pathlib.Path(STUB_STATE) / "ctx-size.txt"
    ctx_cfg = {"limit": 6000}

    class _CtxBudgetStub(http.server.BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            try:
                body = json.loads(raw or b"{}")
            except json.JSONDecodeError:
                body = {}
            messages = body.get("messages") or []
            size = sum(len(str((m or {}).get("content") or "")) for m in messages)
            with ctx_log.open("a", encoding="utf-8") as fh:
                fh.write(f"{size}\n")
            if size > ctx_cfg["limit"]:
                payload = json.dumps({"error": {"message":
                    "The model ran out of context space while processing the request"}}).encode()
                self.send_response(500)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
                return
            content = str((messages[-1] or {}).get("content") or "")
            found = re.search(r"<<<GRAPH\n(.*?)\nGRAPH>>>", content, re.S)
            graph = json.loads(found.group(1)) if found else json.loads(json.dumps(base_stub))
            payload = json.dumps({"choices": [{"message": {"role": "assistant",
                        "content": json.dumps(graph)}}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args):  # noqa: D401
            return

    ctx_srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _CtxBudgetStub)
    threading.Thread(target=ctx_srv.serve_forever, daemon=True).start()
    big_repo = pathlib.Path(tempfile.mkdtemp(prefix="archide-bigctx-"))
    (big_repo / "big.py").write_text("\n".join(
        f"def handler_{i}(payload):  # padding line so the base prompt is large" for i in range(150)) + "\n")
    ctx_log.unlink(missing_ok=True)
    put_config({"llm": {"base_url": f"http://127.0.0.1:{ctx_srv.server_address[1]}/v1",
                        "api_key": "", "model": "stub", "mode": "live", "timeout": 60,
                        "max_context_chars": 5000},
                "agent": {"runner": "local"},
                "context": {"compare_docs": False, "extract_aspects": False, "aspect_passes": False,
                            "reconcile_fix": False, "reconcile_report": False}})
    try:
        snap_ctx, events_ctx = run_and_wait(str(big_repo), "builtin", timeout=90)
        sizes = [int(x) for x in ctx_log.read_text().split()] if ctx_log.exists() else []
        ctx_texts = [e.get("text", "") for e in events_ctx]
        check("Ф3.11 a long session trims its context to fit the budget",
              snap_ctx.get("status") == "done" and sizes and max(sizes) <= 5000
              and any("context trimmed" in t for t in ctx_texts),
              f"status={snap_ctx.get('status')} max={max(sizes) if sizes else None} "
              f"events={[t for t in ctx_texts if 'context' in t][:1]}")
    finally:
        ctx_srv.shutdown()
        ctx_srv.server_close()
        shutil.rmtree(big_repo, ignore_errors=True)
    put_config({"llm": {"mode": "mock", "max_context_chars": 60000}})

    # Ф8.2/Ф8.3 - code generation handoff + graph diff (acceptance loop)
    codegen_log = pathlib.Path(STUB_STATE) / "codegen.jsonl"
    codegen_cfg = {"unsafe": False}

    class _CodegenStub(http.server.BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            try:
                body = json.loads(raw or b"{}")
            except json.JSONDecodeError:
                body = {}
            content = str(((body.get("messages") or [{}])[-1] or {}).get("content") or "")
            with codegen_log.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps({"prompt": content[:400]}, ensure_ascii=False) + "\n")
            files = {"README.md": "# generated\n", "src/app.py": "print('ok')\n"}
            if codegen_cfg["unsafe"]:
                files["../evil.py"] = "boom"
                files["/abs.py"] = "boom"
            payload = json.dumps({"choices": [{"message": {"role": "assistant",
                        "content": json.dumps({"files": files})}}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args):  # noqa: D401
            return

    cg_srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _CodegenStub)
    threading.Thread(target=cg_srv.serve_forever, daemon=True).start()
    codegen_log.unlink(missing_ok=True)
    put_config({"llm": {"base_url": f"http://127.0.0.1:{cg_srv.server_address[1]}/v1",
                        "api_key": "", "model": "stub", "mode": "live", "timeout": 60}})
    seed = {"nodes": [
        {"id": "system://cg", "type": "System", "name": "cg", "parent": None, "evidence": ["a"]},
        {"id": "container://cg/c", "type": "Container", "name": "ctr", "parent": "system://cg", "evidence": ["a"]},
        {"id": "component://cg/core", "type": "Component", "name": "Core", "parent": "container://cg/c", "evidence": ["a"]},
        {"id": "iface://cg/api", "type": "Interface", "name": "API", "parent": "component://cg/core", "evidence": ["a"]},
    ], "edges": [{"source": "component://cg/core", "target": "iface://cg/api", "type": "exposes"}]}
    req("PUT", "/api/models/cg", {"graph": seed})
    try:
        st_cg, gen = req("POST", "/api/models/cg/codegen", {"node": "component://cg/core", "target": "cgrepo"},
                         timeout=90)
        prompt_text = codegen_log.read_text() if codegen_log.exists() else ""
        repo = pathlib.Path(str(gen.get("repo") or ""))
        check("Ф8.2 the code-generation agent materialises a repository",
              st_cg == 200 and gen.get("count") == 2 and (repo / "README.md").is_file()
              and (repo / "src" / "app.py").is_file() and "Work package" in prompt_text,
              f"status={st_cg} count={gen.get('count')} repo={repo}")
        codegen_cfg["unsafe"] = True
        st_cg2, gen2 = req("POST", "/api/models/cg/codegen", {"node": "component://cg/core", "target": "cgunsafe"},
                           timeout=90)
        skipped_paths = [s.get("path") for s in (gen2.get("skipped") or []) if isinstance(s, dict)]
        check("Ф8.2 unsafe paths from the agent are refused",
              st_cg2 == 200 and "../evil.py" in skipped_paths and "/abs.py" in skipped_paths
              and not (pathlib.Path(str(gen2.get("repo"))) / "evil.py").exists(),
              f"skipped={gen2.get('skipped')}")
        # Ф8.2b - an unparseable answer is retried, oversized files are skipped
        codegen_calls = {"n": 0}

        class _FlakyStub(http.server.BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                codegen_calls["n"] += 1
                if codegen_calls["n"] == 1:
                    content = "Sure! Here is the project you asked for. (no JSON at all)"
                else:
                    content = json.dumps({"files": {
                        "README.md": "# ok\n",
                        "src/big.py": "# " + "x" * 400 + "\n",
                    }})
                payload = json.dumps({"choices": [{"message": {"role": "assistant", "content": content}}]}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):  # noqa: D401
                return

        flaky_srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _FlakyStub)
        threading.Thread(target=flaky_srv.serve_forever, daemon=True).start()
        put_config({"llm": {"base_url": f"http://127.0.0.1:{flaky_srv.server_address[1]}/v1",
                            "api_key": "", "model": "stub", "mode": "live", "timeout": 60},
                    "codegen": {"max_file_chars": 100, "max_retries": 2}})
        try:
            st_rb, gen_rb = req("POST", "/api/models/cg/codegen",
                                {"node": "component://cg/core", "target": "cgretry"}, timeout=90)
            rb_files = gen_rb.get("files") or []
            rb_skipped = [s.get("path") for s in (gen_rb.get("skipped") or []) if isinstance(s, dict)]
            check("Ф8.2b an unparseable answer is retried and the project is delivered",
                  st_rb == 200 and gen_rb.get("retries") == 1 and "README.md" in rb_files,
                  f"retries={gen_rb.get('retries')} files={rb_files}")
            check("Ф8.2b an oversized file is skipped with a reason",
                  "src/big.py" in rb_skipped
                  and any("too large" in (s.get("reason") or "")
                          for s in (gen_rb.get("skipped") or []) if isinstance(s, dict)),
                  str(gen_rb.get("skipped"))[:160])
        finally:
            flaky_srv.shutdown()
            flaky_srv.server_close()
        put_config({"codegen": {"max_file_chars": 60000, "max_retries": 2}})

        st_diff, dd = req("POST", "/api/graphdiff",
                          {"target": seed, "result": {"nodes": [
                              {"id": "component://x", "type": "Component", "name": "Core"},
                              {"id": "component://x/new", "type": "Component", "name": "Extra"}], "edges": []}})
        check("Ф8.3 the graph diff scores the delivered repository",
              st_diff == 200 and dd["summary"]["matched"] == 1 and dd["summary"]["missing"] == 3
              and dd["summary"]["extra"] == 1 and dd["verdict"] == "gaps"
              and dd["by_aspect"].get("structure", {}).get("extra") == 1,
              str(dd.get("summary")))
    finally:
        cg_srv.shutdown()
        cg_srv.server_close()
    codegen_cfg["unsafe"] = False
    put_config({"llm": {"mode": "mock"}})

    # --- review fixes -----------------------------------------------------
    from backend import model_store as ms  # noqa: E402

    # (1) saving a model must not delete a differently-named model
    tdir = pathlib.Path(tempfile.mkdtemp(prefix="archide-store-"))
    tiny = {"nodes": [{"id": "system://a", "type": "System", "name": "a", "parent": None, "evidence": ["x"]}],
            "edges": []}
    ms.save_model(json.loads(json.dumps(tiny)), tdir, "X.git")
    ms.save_model(json.loads(json.dumps(tiny)), tdir, "X")
    check("fix(1) saving a model keeps a `.git`-named sibling",
          (tdir / "X.git.json").is_file() and (tdir / "X.json").is_file(),
          str(sorted(q.name for q in tdir.iterdir())))

    ms.save_model(json.loads(json.dumps(tiny)), tdir, "legacy.git")
    moved = ms.migrate_legacy_names(tdir)
    check("fix(1) the legacy migration renames without deleting",
          "legacy" in moved and (tdir / "legacy.json").is_file() and not (tdir / "legacy.git.json").exists(),
          f"{moved} {sorted(q.name for q in tdir.iterdir())}")
    shutil.rmtree(tdir, ignore_errors=True)

    # (2) a scoped acceptance verdict ignores out-of-scope differences
    tgt = {"nodes": [
        {"id": "system://t", "type": "System", "name": "T", "parent": None, "evidence": ["t"]},
        {"id": "component://t/in", "type": "Component", "name": "In", "parent": "system://t", "evidence": ["t"]},
        {"id": "component://t/out", "type": "Component", "name": "Out", "parent": "system://t", "evidence": ["t"]},
    ], "edges": []}
    res = {"nodes": [
        {"id": "system://t", "type": "System", "name": "T", "parent": None, "evidence": ["t"]},
        {"id": "component://t/in", "type": "Component", "name": "In", "parent": "system://t", "evidence": ["t"]},
        {"id": "module://t/out", "type": "Module", "name": "Out", "parent": "system://t", "evidence": ["t"]},
    ], "edges": []}
    st_s, d_s = req("POST", "/api/graphdiff", {"target": tgt, "result": res, "scope": "component://t/in"})
    check("fix(2) an out-of-scope change does not fail a scoped verdict",
          st_s == 200 and d_s.get("verdict") == "ok" and d_s["summary"]["changed"] == 0,
          json.dumps(d_s.get("summary")))
    st_u, d_u = req("POST", "/api/graphdiff", {"target": tgt, "result": res})
    check("fix(2) without a scope the same change still fails the verdict",
          st_u == 200 and d_u.get("verdict") == "gaps" and d_u["summary"]["changed"] == 1,
          json.dumps(d_u.get("summary")))

    # (5) a scaffolded model keeps the case of its name
    st_c, sc_c = req("POST", "/api/models/TplCase/scaffold", {"template": "cli"})
    ids_c = [n["id"] for n in (sc_c.get("model") or {}).get("nodes") or []]
    check("fix(5) a scaffolded model keeps the case of its name",
          st_c == 200 and any("://TplCase" in i for i in ids_c), str(ids_c[:3]))

    # --- Ф6.2: feedback (explicit/implicit) attributed to what it is about -----
    st_f1, f1 = req("POST", "/api/feedback",
                    {"user": "arch", "kind": "explicit", "signal": "up", "comment": "good synthesis",
                     "about": {"turn": 123.0, "run": "r-1", "model": "TripApproval", "view": "c4"}})
    check("Ф6.2 explicit feedback is recorded", st_f1 == 200 and f1.get("feedback", {}).get("signal") == "up",
          f"{st_f1} {json.dumps(f1)[:150]}")

    req("POST", "/api/feedback", {"user": "arch", "kind": "implicit", "signal": "accepted",
                                  "about": {"run": "r-1", "applied": 3, "model": "TripApproval"}})
    req("POST", "/api/feedback", {"user": "arch", "kind": "implicit", "signal": "rejected",
                                  "about": {"run": "r-2", "applied": 0, "model": "TripApproval"}})
    req("POST", "/api/feedback", {"user": "other", "kind": "explicit", "signal": "down",
                                  "about": {"run": "r-9"}})

    st_fa, fb = req("GET", "/api/feedback?user=arch&limit=50")
    items = fb.get("feedback") or []
    check("Ф6.2 feedback is stored and read back",
          st_fa == 200 and len(items) == 3 and items[0]["signal"] == "up", f"{st_fa} {len(items)}")

    check("Ф6.2 feedback is attributed to what it is about",
          items[0]["about"].get("run") == "r-1" and items[0]["about"].get("model") == "TripApproval"
          and items[1]["about"].get("applied") == 3,
          json.dumps([i.get("about") for i in items])[:220])

    st_fo, other_fb = req("GET", "/api/feedback?user=other")
    check("Ф6.2 feedback is isolated per architect",
          len(other_fb.get("feedback") or []) == 1, json.dumps(other_fb)[:140])

    st_fs, fsum = req("GET", "/api/feedback/summary?user=arch")
    agg = fsum.get("summary") or {}
    check("Ф6.2 feedback is summarised for later reflection",
          st_fs == 200 and agg.get("total") == 3 and (agg.get("by_signal") or {}).get("up") == 1
          and (agg.get("by_kind") or {}).get("implicit") == 2
          and (agg.get("by_model") or {}).get("TripApproval") == 3,
          json.dumps(agg)[:220])

    st_fb, bad = req("POST", "/api/feedback", {"user": "arch", "kind": "explicit", "signal": "up"})
    check("Ф6.2 feedback without attribution is rejected",
          st_fb == 400 and "about" in str(bad.get("detail") or ""), f"{st_fb} {bad}")

    st_fc, bad2 = req("POST", "/api/feedback", {"user": "arch", "kind": "explicit", "signal": "meh",
                                                "about": {"run": "r-1"}})
    check("Ф6.2 an unknown signal is rejected", st_fc == 400, f"{st_fc} {bad2}")

    # --- лимит вывода LLM ---------------------------------------------------
    from agent import core as agent_core  # noqa: E402
    payloads = []
    llm_seen = http.server.ThreadingHTTPServer(("127.0.0.1", 0), type("H", (http.server.BaseHTTPRequestHandler,), {
        "do_POST": lambda self: (
            payloads.append(json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")),
            self.send_response(200),
            self.send_header("Content-Type", "application/json"),
            self.end_headers(),
            self.wfile.write(json.dumps({"choices": [{"message": {"content": "{}"}}]}).encode()),
        )[-1],
        "log_message": lambda *a: None,
    }))
    threading.Thread(target=llm_seen.serve_forever, daemon=True).start()
    try:
        agent_core.call_llm({"base_url": f"http://127.0.0.1:{llm_seen.server_address[1]}/v1", "api_key": "",
                             "model": "stub", "timeout": 10, "max_tokens": 4096},
                            [{"role": "user", "content": "hi"}])
        check("LLM: в запросе задан лимит вывода (иначе JSON обрывается)",
              payloads and int(payloads[0].get("max_tokens") or 0) == 4096,
              json.dumps(payloads[:1])[:160])
        payloads.clear()
        agent_core.call_llm({"base_url": f"http://127.0.0.1:{llm_seen.server_address[1]}/v1", "api_key": "",
                             "model": "stub", "timeout": 10}, [{"role": "user", "content": "hi"}])
        empty_calls = {"n": 0}

        class _Flaky(http.server.BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                empty_calls["n"] += 1
                body = {"choices": [{"message": {"content": "ok"}}]} if empty_calls["n"] > 1 \
                    else {"choices": [{"message": {"content": ""}}]}
                raw = json.dumps(body).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def log_message(self, *args):  # noqa: D401
                return

        flaky = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Flaky)
        threading.Thread(target=flaky.serve_forever, daemon=True).start()
        try:
            result = agent_core.call_llm({"base_url": f"http://127.0.0.1:{flaky.server_address[1]}/v1",
                                          "api_key": "", "model": "stub", "timeout": 10, "max_tokens": 128,
                                          "empty_retries": 2},
                                         [{"role": "user", "content": "hi"}])
            check("LLM: пустой ответ повторяется, а не роняет прогон",
                  empty_calls["n"] >= 2 and (result.get("content") or "").strip() == "ok",
                  f"вызовов={empty_calls['n']} content={result.get('content')!r}")
        finally:
            flaky.shutdown()
            flaky.server_close()

        check("LLM: без настройки лимит не задаётся (reasoning-модели)",
              payloads and "max_tokens" not in payloads[-1],
              json.dumps(payloads[-1:])[:160])
    finally:
        llm_seen.shutdown()
        llm_seen.server_close()

    # --- понятная диагностика пустого ответа --------------------------------
    try:
        agent_core.parse_graph("")
        check("диагностика: пустой ответ объясняет причину", False, "исключения не было")
    except ValueError as exc:
        message = str(exc)
        check("диагностика: пустой ответ объясняет причину",
              "reasoning" in message and "context window" in message
              and "max_context_chars" in message and "max_tokens" in message,
              message[:240])

    # --- описание аспектов для архитектора --------------------------------
    from backend import archdoc as archdoc_mod  # noqa: E402

    demo_graph = {"nodes": [
        {"id": "system://d", "type": "System", "name": "Demo", "parent": None, "evidence": ["x"]},
        {"id": "container://d/api", "type": "Container", "name": "API", "parent": "system://d", "evidence": ["x"]},
        {"id": "data://d/order", "type": "DataEntity", "name": "Order", "parent": "container://d/api", "evidence": ["x"]},
        {"id": "data://d/item", "type": "DataEntity", "name": "Item", "parent": "container://d/api", "evidence": ["x"]},
        {"id": "iface://d/http", "type": "Interface", "name": "HTTP API", "parent": "container://d/api", "evidence": ["x"]},
        {"id": "process://d/approve", "type": "Process", "name": "Approval", "parent": "system://d", "evidence": ["x"]},
        {"id": "activity://d/submit", "type": "Activity", "name": "Submit", "parent": "process://d/approve", "evidence": ["x"]},
    ], "edges": [
        {"source": "container://d/api", "target": "data://d/order", "type": "reads"},
        {"source": "container://d/api", "target": "data://d/item", "type": "writes"},
    ]}
    summary = archdoc_mod.aspect_summary(demo_graph, "data")
    check("описание аспекта: счётчики и типы",
          summary["count"] == 2 and summary["by_type"].get("DataEntity") == 2,
          json.dumps(summary)[:200])
    check("описание аспекта: текст для архитектора",
          len(summary.get("summary") or "") > 40
          and "DataEntity" in summary["summary"]
          and "2" in summary["summary"],
          (summary.get("summary") or "")[:200])
    check("описание аспекта: связи с другими аспектами учтены",
          summary.get("cross_links", 0) >= 1, json.dumps(summary)[:200])

    doc = archdoc_mod.build("Demo", demo_graph)
    md = doc["markdown"]
    check("документация: у аспекта есть текстовое описание",
          "### Data" in md and "DataEntity" in md and "element(s)" in md,
          md[md.find("### Data"):md.find("### Data") + 200] if "### Data" in md else md[:200])
    check("документация: есть разделы «сценарии» и «риски»",
          "## " in md and ("Scenario" in md or "Сценар" in md) and ("Risk" in md or "Риск" in md),
          " | ".join(l for l in md.splitlines() if l.startswith("## "))[:200])

    req("PUT", "/api/models/Demo", {"graph": demo_graph})
    st_as, asum = req("GET", "/api/models/Demo/aspects/data")
    check("API: описание аспекта доступно архитектору",
          st_as == 200 and (asum.get("summary") or "") and asum.get("count") == 2,
          f"{st_as} {json.dumps(asum)[:160]}")

    # --- синтез: полнота уровней C4 и аспектов ----------------------------
    from backend import prompt as prompt_mod  # noqa: E402
    from backend import config as config_mod  # noqa: E402
    from backend import metamodel as metamodel_mod  # noqa: E402

    design = prompt_mod.build_design_prompt("Example", {"max_chars": 1000}, 3)
    check("синтез: промпт требует все уровни C4",
          all(t in design for t in ("System", "Container", "Component", "Module"))
          and "L1" in design and "L4" in design,
          design[:200])
    check("синтез: промпт требует связи между структурными элементами",
          "CONNECT the structural elements" in design and "calls" in design
          and "depends_on" in design, design[-300:])
    check("синтез: промпт требует все аспекты",
          "aspect" in design.lower() and "interface" in design.lower()
          and "data" in design.lower() and "behaviour" in design.lower()
          and "deployment" in design.lower() and "quality" in design.lower(),
          design[:200])

    # R11: the prompt states the edge endpoint rules (convergence)
    from backend.prompt import build_prompt as _build_prompt
    _pr = _build_prompt("x", {"max_chars": 1000})
    check("R11 edge endpoint rules are in the prompt",
          "Edge endpoint rules" in _pr and "`flows_to`" in _pr and "`reads`" in _pr, _pr[-300:])

    # R11: the conversation is bounded between passes, and retrieval omits sources
    _rs = agent_core.Session("x", [("a.py", "x")], {"mode": "live"})
    _rs.messages = [{"role": "user", "content": "base"}, {"role": "assistant", "content": "a"},
                    {"role": "user", "content": "b"}]
    _rs.reset_keep_base()
    check("R11 the session keeps only the base between passes",
          len(_rs.messages) == 1 and _rs.messages[0]["content"] == "base", str(_rs.messages))

    from backend.prompt import build_aspect_prompt as _bap
    _ap = _bap("r", "data", ["DataEntity"], ["reads"], {}, "{}", 3, [("f.py", "SECRET")], retrieval=True)
    check("R11 a retrieval aspect prompt does not inline sources",
          "SECRET" not in _ap and "How to work" in _ap, _ap[-120:])
    _ap2 = _bap("r", "data", ["DataEntity"], ["reads"], {}, "{}", 3, [("f.py", "SECRET")], retrieval=False)
    check("R11 a normal aspect prompt still carries sources", "SECRET" in _ap2, _ap2[-120:])

    from backend import merge as merge_mod  # noqa: E402

    demo = {"nodes": [
        {"id": "system://d", "type": "System", "name": "D", "parent": None, "evidence": ["x"]},
        {"id": "container://d/c", "type": "Container", "name": "C", "parent": "system://d", "evidence": ["x"]},
        {"id": "component://d/k", "type": "Component", "name": "K", "parent": "container://d/c", "evidence": ["x"]},
        {"id": "module://d/m", "type": "Module", "name": "M", "parent": "component://d/k", "evidence": ["x"]},
        {"id": "role://d/r", "type": "Role", "name": "R", "parent": "system://d", "evidence": ["x"]},
    ], "edges": []}
    cov = merge_mod.coverage_report(demo)
    check("система сообщает покрытие уровней C4",
          cov.get("levels", {}).get("L1") == 1 and cov["levels"].get("L4") == 1
          and cov.get("missing_levels") == [], json.dumps(cov)[:200])
    hierarchy = cov.get("hierarchy") or []
    check("система сообщает иерархию уровней (плоскости и их состав)",
          any(item.get("type") == "Container" and item.get("children", 0) >= 1 for item in hierarchy),
          json.dumps(hierarchy)[:200])
    check("система сообщает покрытие аспектов",
          cov.get("aspects", {}).get("structure") == 4
          and "quality" in cov.get("missing_aspects", []),
          json.dumps(cov)[:200])

    defaults = config_mod.DEFAULT_CONFIG.get("context") or {}
    listed = set(defaults.get("aspect_list") or [])
    covered = set(metamodel_mod.ASPECTS.keys()) - {"structure"}
    check("синтез: список аспектов покрывает метамодель",
          covered <= listed, f"нет: {sorted(covered - listed)}")

    # --- agents: совместимость с runner'ом --------------------------------
    st_ag, ag = req("GET", "/api/agents")
    items = {a.get("id"): a for a in (ag.get("agents") or [])}
    check("агенты сообщают, нужен ли им docker",
          st_ag == 200 and items.get("builtin", {}).get("requires_docker") is False
          and items.get("kilocode", {}).get("requires_docker") is True,
          json.dumps({k: v.get("requires_docker") for k, v in items.items()}))

    put_config({"agent": {"runner": "local"}})
    st_local, ag_local = req("GET", "/api/agents")
    check("при runner=local возвращается признак совместимости",
          st_local == 200 and all("requires_docker" in a for a in (ag_local.get("agents") or [])),
          json.dumps(ag_local)[:160])

    # --- Ф12.7: OTLP-трейсы (опционально) ------------------------------------
    otlp_seen = []
    class _Otlp(http.server.BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            try:
                otlp_seen.append(json.loads(raw or b"{}"))
            except json.JSONDecodeError:
                otlp_seen.append({"raw": raw[:200].decode("utf-8", "ignore")})
            self.send_response(200)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *args):  # noqa: D401
            return

    otlp = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Otlp)
    threading.Thread(target=otlp.serve_forever, daemon=True).start()
    from backend import tracing as tracing_mod  # noqa: E402
    put_config({"tracing": {"enabled": True,
                            "endpoint": f"http://127.0.0.1:{otlp.server_address[1]}",
                            "service": "archide-test"}})
    try:
        tracing_mod.emit("archide.run", {"run.id": "r-1", "run.status": "done"}, 10.0, 12.5,
                         {"model": "TripApproval", "nodes": 42})
        tracing_mod.flush()
        check("Ф12.7 трейсы уходят в OTLP-коллектор", len(otlp_seen) >= 1,
              f"получено {len(otlp_seen)}")
        payload = otlp_seen[-1] if otlp_seen else {}
        blob = json.dumps(payload, ensure_ascii=False)
        check("Ф12.7 полезная нагрузка OTLP содержит ресурс и спан",
              "resourceSpans" in blob and "archide.run" in blob and "archide-test" in blob,
              blob[:200])
        check("Ф12.7 у спана есть идентификаторы и длительность",
              bool(payload.get("resourceSpans")) and
              any(s.get("traceId") and s.get("spanId") and s.get("endTimeUnixNano")
                  for rs in payload.get("resourceSpans", [])
                  for ss in rs.get("scopeSpans", [])
                  for s in ss.get("spans", [])),
              blob[:200])
    finally:
        otlp.shutdown()
        otlp.server_close()
        put_config({"tracing": {"enabled": False}})

    # --- Ф12.2: метрики и структурные логи ----------------------------------
    st_m, _hm, _cm, raw_m = req_cookies("GET", "/metrics")
    text = raw_m.decode("utf-8", "ignore")
    check("Ф12.2 /metrics отдаётся", st_m == 200 and "archide_info" in text, f"{st_m} len={len(text)}")
    check("Ф12.2 метрики в формате Prometheus",
          "# HELP archide_info" in text and "# TYPE archide_info gauge" in text
          and "archide_runs_total" in text and "archide_requests_total" in text,
          text[:200])
    check("Ф12.2 есть метрики процесса и сборки",
          "archide_uptime_seconds" in text and "archide_llm_calls_total" in text
          and "archide_graph_nodes" in text,
          text[:200])

    # счётчик запросов растёт: два обращения к известному маршруту
    req("GET", "/api/agents")
    req("GET", "/api/agents")
    _s2, _h2, _c2, raw_m2 = req_cookies("GET", "/metrics")
    text2 = raw_m2.decode("utf-8", "ignore")
    import re as _re
    m = _re.search(r'archide_requests_total\{[^}]*route="/api/agents"[^}]*\} (\d+)', text2)
    check("Ф12.2 счётчик запросов считает по маршруту",
          bool(m) and int(m.group(1)) >= 2, f"match={m.group(0) if m else None}")

    # структурная строка доступа
    from backend import metrics as metrics_mod  # noqa: E402
    line = metrics_mod.access_line("GET", "/healthz", 200, 0.0123, "alice")
    parsed = json.loads(line)
    check("Ф12.2 структурный лог — одна JSON-строка",
          parsed.get("path") == "/healthz" and parsed.get("status") == 200
          and parsed.get("user") == "alice" and "duration_ms" in parsed,
          line[:160])

    # метрики LLM: вызов через стаб-IdP-подобный эндпоинт не нужен —
    # проверяем, что наблюдение записывается и отдаётся
    metrics_mod.observe_llm(1.5, "ok")
    metrics_mod.observe_llm(2.5, "error")
    _s3, _h3, _c3, raw_m3 = req_cookies("GET", "/metrics")
    text3 = raw_m3.decode("utf-8", "ignore")
    check("Ф12.2 вызовы LLM наблюдаются по исходу",
          "# HELP archide_llm_calls_total" in text3
          and "# TYPE archide_llm_call_seconds summary" in text3
          and "archide_llm_call_seconds_count" in text3,
          " | ".join(l for l in text3.splitlines() if "llm" in l)[:200])

    # --- Ф12.1: OIDC-аутентификация -----------------------------------------
    idp_log = pathlib.Path(STUB_STATE) / "idp.jsonl"
    idp_log.unlink(missing_ok=True)

    class _Idp(http.server.BaseHTTPRequestHandler):
        def _json(self, code, payload):
            raw = json.dumps(payload).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):  # noqa: N802
            if self.path.startswith("/.well-known/openid-configuration"):
                return self._json(200, {"issuer": idp_url,
                                        "authorization_endpoint": idp_url + "/authorize",
                                        "token_endpoint": idp_url + "/token",
                                        "userinfo_endpoint": idp_url + "/userinfo"})
            if self.path.startswith("/userinfo"):
                return self._json(200, {"sub": "u-1", "email": "alice@example.local",
                                        "preferred_username": "alice"})
            if self.path.startswith("/authorize"):
                return self._json(200, {"ok": True})
            return self._json(404, {"detail": "not found"})

        def do_POST(self):  # noqa: N802
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode("utf-8", "ignore")
            with idp_log.open("a", encoding="utf-8") as fh:
                fh.write(raw + "\n")
            if "code=good" in raw:
                return self._json(200, {"access_token": "at-good", "id_token": "it",
                                        "token_type": "Bearer"})
            return self._json(400, {"error": "invalid_grant"})

        def log_message(self, *args):  # noqa: D401
            return

    idp = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Idp)
    threading.Thread(target=idp.serve_forever, daemon=True).start()
    idp_url = f"http://127.0.0.1:{idp.server_address[1]}"

    # seed Bob's private (Cyrillic + short-ID) document while auth is off — to prove that,
    # under OIDC, another identity cannot reach it via a spoofed ?user=/body user (IDOR).
    _bs, _bh, _bc, _bb = req_cookies("POST", "/api/docs",
                                     {"user": "bob", "name": "bob-secret.md",
                                      "content": "Секретный план: заявка СЕКРЕТ-BOB-777 на командировку в Alauda."})
    bob_doc = json.loads(_bb or b"{}").get("id")

    put_config({"auth": {"mode": "oidc", "issuer": idp_url, "client_id": "archide-web",
                         "client_secret": "s3cret", "session_secret": "test-session-secret"}})
    session = {}  # the alice session cookie, captured in the try; used to switch OIDC off
    try:
        st_o, _h, _c, _b = req_cookies("GET", "/api/agents")
        check("Ф12.1 без сессии защищённый API отвечает 401", st_o == 401, str(st_o))

        # R11/A1: the stateless formal-validator tool stays reachable to the
        # reconstruction agent (sandbox, no OIDC session) — the single oracle.
        st_v, _hv, _cv, vb = req_cookies("POST", "/api/validate", {"graph": {"nodes": [
            {"id": "sys://x", "type": "System", "name": "x", "parent": None, "evidence": ["a"]}]}})
        vbody = json.loads(vb or b"{}")
        check("R11/A1 stateless /api/validate доступен агенту без сессии",
              st_v == 200 and (vbody.get("validation") or {}).get("ok") is True,
              f"{st_v} {str(vb)[:120]}")

        st_l, lh, lc, _b = req_cookies("GET", "/auth/login")
        loc = lh.get("Location") or ""
        check("Ф12.1 вход ведёт на IdP и выставляет state",
              st_l in (302, 303) and "/authorize" in loc and "state=" in loc
              and any("state" in k for k in lc),
              f"{st_l} {loc[:90]} cookies={list(lc)}")

        state = next((v for k, v in lc.items() if "state" in k), "")
        st_c, _ch, cc, _b = req_cookies("GET", f"/auth/callback?code=good&state={state}", cookies=lc)
        check("Ф12.1 успешный callback выдаёт сессию",
              st_c in (200, 302, 303) and any("session" in k for k in cc), f"{st_c} cookies={list(cc)}")

        session = {k: v for k, v in cc.items() if "session" in k}
        st_a, _h2, _c2, body = req_cookies("GET", "/api/agents", cookies=session)
        check("Ф12.1 с сессией защищённый API доступен", st_a == 200, str(st_a))

        # Ф12.1b: per-user isolation under OIDC — the session identity wins over a
        # spoofed ?user=/body user (no IDOR into another architect's documents).
        _s, _h, _c, raw = req_cookies("GET", "/api/docs?user=bob", cookies=session)
        listed = [d.get("id") for d in (json.loads(raw or b"{}").get("docs") or [])]
        check("Ф12.1b IDOR: сессия не видит документы другого пользователя через ?user=",
              bob_doc not in listed, f"bob_doc={bob_doc} listed={listed}")
        st_d, _h, _c, _b = req_cookies("GET", f"/api/docs/{bob_doc}?user=bob", cookies=session)
        check("Ф12.1b IDOR: GET /api/docs/<чужой> с ?user= не отдаёт документ", st_d == 404, str(st_d))
        _s, _h, _c, rb = req_cookies("POST", "/api/rag/search",
                                     {"user": "bob", "query": "СЕКРЕТ-BOB-777"}, cookies=session)
        rres = json.loads(rb or b"{}").get("results") or []
        check("Ф12.1b IDOR: /api/rag/search не ищет чужие документы по spoofed user",
              all(r.get("doc") != bob_doc for r in rres), str(rres)[:140])
        _s, _h, _c, ab = req_cookies("POST", "/api/rag/answer",
                                     {"user": "bob", "query": "СЕКРЕТ-BOB-777"}, cookies=session)
        achunks = json.loads(ab or b"{}").get("chunks") or []
        check("Ф12.1b IDOR: /api/rag/answer не отвечает по чужим документам",
              all((c or {}).get("doc") != bob_doc for c in achunks), str(achunks)[:140])

        # Ф12.1b: an unauthenticated PUT must not overwrite the config (e.g. disable OIDC
        # or repoint llm.base_url to exfiltrate the api_key).
        st_p, _h, _c, _b = req_cookies("PUT", "/api/config", {"auth": {"mode": "none"}})
        check("Ф12.1b do_PUT без сессии не может изменить конфиг (401)", st_p == 401, str(st_p))
        st_pp, _h, _c, _b = req_cookies("PUT", "/api/projects/evil", {"name": "evil"})
        check("Ф12.1b do_PUT проектов без сессии отклоняется (401)", st_pp == 401, str(st_pp))

        prompts = [line for line in idp_log.read_text().splitlines() if line.strip()]
        check("Ф12.1 код обменивается на токен у IdP",
              any("grant_type=authorization_code" in p for p in prompts), str(prompts)[:140])

        # личность берётся из сессии: диалог без параметра user — это диалог alice
        req_cookies("POST", "/api/dialogue", {"user": "alice", "role": "user", "text": "oidc turn"},
                    cookies=session)
        _s, _h3, _c3, raw = req_cookies("GET", "/api/dialogue", cookies=session)
        turns = json.loads(raw or b"{}").get("turns") or []
        check("Ф12.1 личность пользователя берётся из claims",
              any(t.get("text") == "oidc turn" for t in turns), json.dumps(turns)[:140])

        # платформа регистрирует redirect_uri как https://<host>/callback —
        # приложение обязано принимать и этот путь
        st_l2, lh2, lc2, _b = req_cookies("GET", "/callback")
        check("Ф12.1 платформенный путь /callback принимается как callback",
              st_l2 in (302, 401), f"{st_l2}")
        st_c2, _ch2, cc2, _b = req_cookies("GET", f"/callback?code=good&state={state}", cookies=lc)
        check("Ф12.1 по /callback выдаётся та же сессия",
              st_c2 in (200, 302, 303) and any("session" in k for k in cc2),
              f"{st_c2} cookies={list(cc2)}")

        st_bad, _h4, _c4, _b = req_cookies("GET", f"/auth/callback?code=bad&state={state}", cookies=lc)
        check("Ф12.1 неверный код не даёт сессию", st_bad in (400, 401), str(st_bad))

        st_h, _h5, _c5, _b = req_cookies("GET", "/healthz")
        check("Ф12.1 health остаётся открытым", st_h == 200, str(st_h))

        st_out, _h6, oc, _b = req_cookies("POST", "/auth/logout", cookies=session)
        check("Ф12.1 выход очищает сессию",
              st_out in (200, 302, 303), f"{st_out} cookies={list(oc)}")
        cleared = {k: v for k, v in oc.items() if "session" in k} or {"archide_session": ""}
        st_after, _h7, _c7, _b = req_cookies("GET", "/api/agents", cookies=cleared)
        check("Ф12.1 после выхода сессия не принимается", st_after == 401, str(st_after))
    finally:
        idp.shutdown()
        idp.server_close()
        # disabling OIDC now needs an authenticated session (the config PUT is guarded)
        req_cookies("PUT", "/api/config", {"auth": {"mode": "none"}}, cookies=session)

    # --- Ф6.1: the dialogue store (per architect, per project, with provenance) --
    req("POST", "/api/projects", {"name": "trip", "repo": "design://trip"})   # the mirror target
    st_d1, t1 = req("POST", "/api/dialogue",
                    {"user": "arch", "role": "user", "text": "design a trip approval service",
                     "project": "trip", "provenance": {"view": "c4", "model": "", "kind": "design"}})
    check("Ф6.1 a dialogue turn is recorded", st_d1 == 200 and t1.get("turn", {}).get("text"),
          f"{st_d1} {json.dumps(t1)[:150]}")

    req("POST", "/api/dialogue", {"user": "arch", "role": "agent", "text": "synthesised TripApproval",
                                  "project": "trip", "provenance": {"run": "r-1", "model": "TripApproval",
                                                                    "applied": 3}})
    req("POST", "/api/dialogue", {"user": "arch", "role": "user", "text": "add a cache component",
                                  "project": "other"})
    req("POST", "/api/dialogue", {"user": "someone", "role": "user", "text": "private note"})

    st_h, hist = req("GET", "/api/dialogue?user=arch&limit=50")
    turns = hist.get("turns") or []
    check("Ф6.1 dialogues are stored and read back in order",
          st_h == 200 and len(turns) == 3 and turns[0]["text"].startswith("design a trip")
          and turns[-1]["text"].startswith("add a cache"),
          f"{st_h} {[t.get('text', '')[:20] for t in turns]}")

    check("Ф6.1 a turn keeps its provenance",
          turns[1].get("provenance", {}).get("run") == "r-1"
          and turns[1]["provenance"].get("model") == "TripApproval"
          and turns[1]["provenance"].get("applied") == 3
          and turns[0]["provenance"].get("view") == "c4",
          json.dumps([t.get("provenance") for t in turns])[:220])

    st_p, per = req("GET", "/api/dialogue?user=arch&project=trip")
    check("Ф6.1 a dialogue is scoped to its project",
          st_p == 200 and len(per.get("turns") or []) == 2
          and all(t.get("project") == "trip" for t in (per.get("turns") or [])),
          json.dumps([t.get("project") for t in (per.get("turns") or [])]))

    st_o, other_user = req("GET", "/api/dialogue?user=someone")
    check("Ф6.1 dialogues are isolated per architect",
          len(other_user.get("turns") or []) == 1
          and (other_user.get("turns") or [])[0]["text"] == "private note",
          json.dumps(other_user)[:160])

    st_s, summ = req("GET", "/api/dialogue/summary?user=arch")
    projs = {d.get("project"): d.get("turns") for d in (summ.get("dialogues") or [])}
    check("Ф6.1 the dialogues are summarised per project",
          st_s == 200 and projs.get("trip") == 2 and projs.get("other") == 1, json.dumps(projs))

    _, proj = req("GET", "/api/projects/trip")
    chat = (proj.get("project") or {}).get("chat") or []
    check("Ф6.1 a project turn is mirrored into the project chat",
          any(c.get("text", "").startswith("design a trip") for c in chat), json.dumps(chat)[:160])

    st_lim, lim = req("GET", "/api/dialogue?user=arch&limit=1")
    check("Ф6.1 the history honours a limit",
          len(lim.get("turns") or []) == 1 and (lim.get("turns") or [])[0]["text"].startswith("add a cache"),
          json.dumps(lim)[:160])

    # --- Ф7.6: a grounded answer (query -> marked chunks -> LLM -> citations) --
    rag_log = pathlib.Path(STUB_STATE) / "rag.jsonl"
    rag_log.unlink(missing_ok=True)

    class _RagStub(http.server.BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            try:
                body = json.loads(raw or b"{}")
            except json.JSONDecodeError:
                body = {}
            content = "".join(str((m or {}).get("content") or "") for m in (body.get("messages") or []))
            with rag_log.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps({"prompt": content[:500]}, ensure_ascii=False) + "\n")
            answer = ("Refunds must be supported within 14 days [1]. "
                      "Unicorns approve refunds on Mars.")
            payload = json.dumps({"choices": [{"message": {"role": "assistant", "content": answer}}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args):  # noqa: D401
            return

    rag_srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _RagStub)
    threading.Thread(target=rag_srv.serve_forever, daemon=True).start()
    # self-contained: the block owns the document it answers from
    req("POST", "/api/docs", {"user": "raguser", "name": "refunds.md", "kind": "md",
                              "content": "# Refunds\n\n- REQ-1: refunds must be supported within 14 days.\n"
                                         "- REQ-2: the customer is notified about the refund.\n"})
    put_config({"llm": {"base_url": f"http://127.0.0.1:{rag_srv.server_address[1]}/v1",
                        "api_key": "", "model": "stub", "mode": "live", "timeout": 30}})
    try:
        st_r, ans = req("POST", "/api/rag/answer", {"user": "raguser", "query": "refunds"})
        prompts = [json.loads(line)["prompt"] for line in rag_log.read_text().splitlines()
                   if line.strip()] if rag_log.exists() else []
        check("Ф7.6 a question is answered from the retrieved marked chunks",
              st_r == 200 and "refund" in str(ans.get("answer") or "").lower()
              and bool(ans.get("chunks")) and any("refund" in p.lower() for p in prompts),
              f"{st_r} {json.dumps(ans)[:150]}")
        gr = ans.get("grounding") or {}
        check("Ф7.6 the answer is attributed claim by claim",
              bool(gr.get("claims")) and len(gr.get("unsupported") or []) >= 1
              and len(gr.get("supported") or []) >= 1,
              json.dumps({k: len(v) for k, v in gr.items() if isinstance(v, list)}))
        check("Ф7.6 every claim carries its source or is marked unsupported",
              all(c.get("fidelity") and (c.get("source") or c.get("fidelity") == "unsupported")
                  for c in (gr.get("claims") or [])),
              json.dumps((gr.get("claims") or [])[:1])[:160])

        st_n, none = req("POST", "/api/rag/answer", {"user": "nobody", "query": "refunds"})
        check("Ф7.6 a question without matching documents is refused clearly",
              st_n == 400 and "document" in str(none.get("detail") or "").lower(), f"{st_n} {none}")
    finally:
        rag_srv.shutdown()
        rag_srv.server_close()
        put_config({"llm": {"mode": "mock"}})

    # --- Ф11: architecture synthesis from a chat description ----------------
    from backend import design as design_mod  # noqa: E402
    from backend import archdoc as archdoc_mod  # noqa: E402

    # the material is the description plus any attached documents
    mat_root, mat_files = design_mod.material(
        "SynthDemo",
        "Система учёта заявок: сотрудник создаёт заявку, руководитель согласует, "
        "бухгалтерия бронирует поездку. Роли: сотрудник, руководитель, бухгалтерия.",
        [{"name": "reqs.md", "content": "- REQ-1: заявка проходит согласование\n"}])
    check("Ф11.1 the synthesis material is the description plus the documents",
          mat_root.is_dir() and len(mat_files) == 2
          and (mat_root / "00-description.md").is_file(), str(mat_files))

    st_syn, syn = req("POST", "/api/design",
                      {"name": "SynthDemo", "project": "SynthDemo",
                       "description": "Система учёта заявок: сотрудник создаёт заявку, "
                                      "руководитель согласует, бухгалтерия бронирует поездку."},
                      timeout=60)
    check("Ф11.1 a description starts a synthesis run",
          st_syn == 200 and syn.get("run_id") and syn.get("files", 0) >= 1,
          f"{st_syn} {json.dumps(syn)[:160]}")

    since_s, events_s, snap_s = 0, [], {}
    deadline = time.time() + 180
    while time.time() < deadline:
        _, snap_s = req("GET", f"/api/runs/{syn['run_id']}?since={since_s}")
        events_s += snap_s.get("events", [])
        since_s = snap_s.get("event_count", since_s)
        if snap_s.get("status") != "running":
            break
        time.sleep(0.4)
    texts_s = [e.get("text", "") for e in events_s]
    graph_s = snap_s.get("graph") or {}
    check("Ф11.1 the synthesis designs a graph from the description",
          snap_s.get("status") == "done" and (graph_s.get("nodes") or [])
          and any("designing the architecture from" in t for t in texts_s),
          f"status={snap_s.get('status')} nodes={len(graph_s.get('nodes') or [])}")

    st_doc, doc = req("GET", "/api/models/SynthDemo/documentation")
    md = doc.get("markdown") or ""
    check("Ф11.3 the model yields architecture documentation",
          st_doc == 200 and len(md) > 300 and "SynthDemo" in md
          and all(h in md for h in ("## 1. Overview", "## 2. C4 decomposition",
                                    "## 4. Relationships", "## 6. Traceability")),
          f"{st_doc} len={len(md)}")

    st_doc2, doc2 = req("GET", "/api/models/no-such-model/documentation")
    check("Ф11.3 documentation for an unknown model is a 404", st_doc2 == 404, str(st_doc2))

    # the documentation must carry the real content, not just headers
    check("Ф11.3 the documentation lists the model's elements",
          md.count("|") >= 20 and doc.get("nodes") and doc.get("edges") is not None
          and "System" in md, f"pipes={md.count('|')} nodes={doc.get('nodes')}")

    # UI: the canvas layout (drag positions and auto-groupings) is stored per model
    st_l0, l0 = req("GET", "/api/models/no-such-model/layout")
    check("UI-layout: an unknown model has an empty layout",
          st_l0 == 200 and l0.get("positions") == {} and l0.get("mode") in (None, "", "auto"),
          json.dumps(l0)[:160])

    st_l1, l1 = req("PUT", "/api/models/layout-demo/layout",
                    {"mode": "manual", "layout": "c4",
                     "positions": {"component://a": {"x": 10, "y": 20}, "component://b": {"x": 30, "y": 40}}})
    st_l2, l2 = req("GET", "/api/models/layout-demo/layout")
    check("UI-layout: positions round-trip through the layout store",
          st_l1 == 200 and l1.get("ok") and st_l2 == 200
          and l2.get("mode") == "manual" and l2.get("layout") == "c4"
          and l2["positions"]["component://b"] == {"x": 30, "y": 40},
          f"{st_l1}/{st_l2} {json.dumps(l2)[:160]}")

    st_l3, l3 = req("PUT", "/api/models/layout-demo/layout", {"positions": "nope"})
    check("UI-layout: a malformed layout is rejected", st_l3 == 400, f"{st_l3} {l3}")

    st_l4, l4 = req("PUT", "/api/models/layout-demo/layout", {"mode": "auto", "layout": "grid", "positions": {}})
    st_l5, l5 = req("GET", "/api/models/layout-demo/layout")
    check("UI-layout: an auto-grouping replaces the manual layout",
          st_l4 == 200 and st_l5 == 200 and l5.get("mode") == "auto"
          and l5.get("layout") == "grid" and l5.get("positions") == {},
          json.dumps(l5)[:160])

    # merge must never emit two entries with the same id: a documented element
    # with the same id but a different name used to collide, which made the whole
    # merged graph invalid ("duplicate node id") and the run status `invalid`
    from backend import merge as merge_mod  # noqa: E402

    code_g = {"nodes": [
        {"id": "system://m", "type": "System", "name": "M", "parent": None, "evidence": ["a"]},
        {"id": "actor://operator", "type": "Actor", "name": "Operator", "parent": "system://m", "evidence": ["a"]},
    ], "edges": []}
    docs_g = {"nodes": [
        {"id": "system://m", "type": "System", "name": "M", "parent": None, "evidence": ["d"]},
        {"id": "actor://operator", "type": "Actor", "name": "Operator (docs)", "parent": "system://m", "evidence": ["d"]},
    ], "edges": []}
    merged_m = merge_mod.merge_graphs(code_g, docs_g)
    ids_m = [n["id"] for n in merged_m["nodes"]]
    check("merge: the merged graph has no duplicate node ids",
          len(ids_m) == len(set(ids_m)) and ids_m.count("actor://operator") == 1, str(ids_m))
    op = [n for n in merged_m["nodes"] if n["id"] == "actor://operator"]
    check("merge: an id-matched element is shared, not a deviation",
          len(op) == 1 and op[0]["sources"] == ["code", "docs"] and op[0]["deviation"] is False,
          str([(n["id"], n.get("sources"), n.get("deviation")) for n in merged_m["nodes"]]))

    # (7b) the material must survive trimming: an aspect pass used to return an
    # empty graph because its prompt (with the sources) was dropped from the tail
    from agent import core as agent_core  # noqa: E402

    def _fit_case(msgs, budget=60000):
        sess = agent_core.Session("repo", [], {"max_context_chars": budget})
        sess.messages = [dict(m) for m in msgs]
        sess._fit()
        return sess.messages, sum(len(m.get("content") or "") for m in sess.messages)

    big = "s" * 134675
    kept, total = _fit_case([{"role": "user", "content": big}, {"role": "user", "content": "p" * 462}])
    check("fix(7b) the base material survives trimming",
          total <= 60000 and len(kept[0].get("content") or "") >= 20000,
          f"{len(kept)} msgs / {total} chars / head={len(kept[0].get('content') or '')}")

    stale = [{"role": "user", "content": "p" * 462}]
    for i in range(6):
        stale += [{"role": "assistant", "content": "a" * 4000}, {"role": "user", "content": "r" * 300}]
    stale.append({"role": "user", "content": big})   # the current aspect prompt with its sources
    kept2, total2 = _fit_case(stale)
    last_len = len(kept2[-1].get("content") or "")
    check("fix(7b) the newest request keeps its sources when older turns are dropped",
          total2 <= 60000 and last_len >= 20000,
          f"{len(kept2)} msgs / {total2} chars / last={last_len}")

    kept3, total3 = _fit_case([{"role": "user", "content": big},
                               {"role": "assistant", "content": "a" * 4000},
                               {"role": "user", "content": "r" * 300}])
    check("fix(7b) a repair round keeps the answer being repaired",
          total3 <= 60000 and len(kept3) == 3 and "a" * 100 in (kept3[1].get("content") or ""),
          f"{len(kept3)} msgs / {total3} chars")

    # (7) the session budget is an actual upper bound
    from agent import core as agent_core  # noqa: E402
    sess = agent_core.Session("repo", [], {"max_context_chars": 1000})
    sess.messages = ([{"role": "user", "content": "s" * 5000}]
                     + [{"role": "assistant", "content": "a" * 300} for _ in range(12)])
    sess._fit()
    size = sum(len(m.get("content") or "") for m in sess.messages)
    check("fix(7) a trimmed session really fits its context budget",
          size <= 1000, f"{len(sess.messages)} messages / {size} chars")

    # Ф8.5 - starter models from templates (scaffolding)
    st, tpl = req("GET", "/api/templates")
    tpl_list = tpl.get("templates") or []
    ids = [t.get("id") for t in tpl_list]
    check("Ф8.5 templates are listed with a description",
          st == 200 and {"web_service", "service_db", "cli"} <= set(ids)
          and all(t.get("title") and t.get("description") and t.get("node_count") for t in tpl_list),
          f"{st} {ids}")

    st, sc = req("POST", "/api/models/tpl-scaffold/scaffold", {"template": "service_db"})
    graph = sc.get("model") or {}
    nodes = graph.get("nodes") or []
    types = [n.get("type") for n in nodes]
    roots = [n for n in nodes if not n.get("parent")]
    check("Ф8.5 a template scaffolds a valid starter model",
          st == 200 and sc.get("ok") and (sc.get("validation") or {}).get("ok")
          and len(roots) == 1 and roots[0].get("type") == "System"
          and "DataStore" in types and "Component" in types and "Interface" in types
          and len(graph.get("edges") or []) >= 3,
          f"{st} {sc.get('detail') or (sc.get('validation') or {}).get('errors')} types={types[:10]}")

    st, stored_tpl = req("GET", "/api/models/tpl-scaffold")
    check("Ф8.5 the scaffolded model is stored and loadable",
          st == 200 and (stored_tpl.get("nodes") or []), f"{st}")

    st, bad_tpl = req("POST", "/api/models/tpl-bad/scaffold", {"template": "nope"})
    check("Ф8.5 an unknown template is rejected", st == 400 and "template" in str(bad_tpl.get("detail") or ""),
          f"{st} {bad_tpl}")

    # Ф8.4 - a repository with only documents (ТЗ) is designed, not reconstructed
    design_repo = pathlib.Path(tempfile.mkdtemp(prefix="archide-design-"))
    (design_repo / "docs").mkdir(parents=True, exist_ok=True)
    (design_repo / "docs" / "tz.md").write_text(
        "# ТЗ: система согласования заявок\n\n"
        "- сотрудник создаёт заявку и отправляет её руководителю;\n"
        "- руководитель согласует или отклоняет;\n"
        "- бухгалтерия бронирует поездку;\n"
        "- данные: заявка, сотрудник, согласование;\n"
        "- роли: сотрудник, руководитель, бухгалтерия.\n",
        encoding="utf-8")
    design_log = pathlib.Path(STUB_STATE) / "design.jsonl"

    class _DesignStub(http.server.BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            try:
                body = json.loads(raw or b"{}")
            except json.JSONDecodeError:
                body = {}
            content = "".join(str((m or {}).get("content") or "") for m in (body.get("messages") or []))
            with design_log.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps({"prompt": content[:300]}, ensure_ascii=False) + "\n")
            payload = json.dumps({"choices": [{"message": {"role": "assistant",
                        "content": json.dumps(base_stub)}}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args):  # noqa: D401
            return

    design_srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _DesignStub)
    threading.Thread(target=design_srv.serve_forever, daemon=True).start()
    design_log.unlink(missing_ok=True)
    put_config({"llm": {"base_url": f"http://127.0.0.1:{design_srv.server_address[1]}/v1",
                        "api_key": "", "model": "stub", "mode": "live", "timeout": 60},
                "agent": {"runner": "local"},
                "context": {"compare_docs": True, "extract_aspects": False, "aspect_passes": False,
                            "reconcile_fix": False, "reconcile_report": False, "design_from_docs": True}})
    try:
        snap_dz, events_dz = run_and_wait(str(design_repo), "builtin", timeout=90)
        dz_texts = [e.get("text", "") for e in events_dz]
        dz_prompts = [json.loads(line)["prompt"] for line in design_log.read_text().splitlines()
                      if line.strip()] if design_log.exists() else []
        check("Ф8.4 an architecture is designed from documentation alone",
              snap_dz.get("status") == "done"
              and any("designing the architecture from" in t for t in dz_texts)
              and any("DESIGNING the architecture" in p for p in dz_prompts)
              and (snap_dz.get("graph") or {}).get("nodes"),
              f"status={snap_dz.get('status')} events={[t for t in dz_texts if 'design' in t][:1]}")
    finally:
        design_srv.shutdown()
        design_srv.server_close()
        shutil.rmtree(design_repo, ignore_errors=True)

    empty_repo = pathlib.Path(tempfile.mkdtemp(prefix="archide-empty-"))
    try:
        snap_empty, events_empty = run_and_wait(str(empty_repo), "builtin", timeout=60)
        check("Ф8.4 a repository without code and documents fails clearly",
              snap_empty.get("status") == "error"
              and "no readable source files or documents" in str(snap_empty.get("error") or ""),
              str(snap_empty.get("error"))[:160])
    finally:
        shutil.rmtree(empty_repo, ignore_errors=True)
    put_config({"llm": {"mode": "mock"}, "context": {"design_from_docs": True}})

    # Ф8.2 - an external coding agent (a CLI command) delivers the repository
    stub_cli = str(pathlib.Path(ROOT) / "tests" / "stub" / "agent-cli")
    os.chmod(stub_cli, 0o755)
    cli_log = pathlib.Path(STUB_STATE) / "agent-cli.jsonl"
    cli_log.unlink(missing_ok=True)
    put_config({"codegen": {"mode": "cli"},
                "codegen_cli": {"command": f"{sys.executable} {stub_cli}", "timeout": 60,
                                "env": {"STUB_STATE": STUB_STATE}}})
    st_cli, gen_cli = req("POST", "/api/models/cg/codegen",
                          {"node": "component://cg/core", "target": "cgcli"}, timeout=90)
    cli_repo = pathlib.Path(str(gen_cli.get("repo") or ""))
    seen = [json.loads(line) for line in cli_log.read_text().splitlines()] if cli_log.exists() else []
    check("Ф8.2 the external CLI agent delivers a repository",
          st_cli == 200 and gen_cli.get("mode") == "cli" and gen_cli.get("exit_code") == 0
          and (cli_repo / "src" / "app.py").is_file() and (cli_repo / "README.md").is_file()
          and gen_cli.get("commit") and pathlib.Path(str(gen_cli.get("log"))).is_file(),
          f"status={st_cli} body={str(gen_cli)[:200]}")
    check("Ф8.2 the task handed to the agent carries the package and markers",
          bool(seen) and "Work package" in seen[-1]["prompt"] and "Traceability markers" in seen[-1]["prompt"],
          str(seen[-1]["prompt"][:120]) if seen else "no log")

    # a failing agent must be reported, not silently accepted
    put_config({"codegen_cli": {"env": {"STUB_FAIL": "1"}}})
    st_bad, gen_bad = req("POST", "/api/models/cg/codegen",
                          {"node": "component://cg/core", "target": "cgclifail"}, timeout=90)
    check("Ф8.2 a failing external agent is reported",
          st_bad == 200 and gen_bad.get("exit_code") == 1 and gen_bad.get("error"),
          f"exit={gen_bad.get('exit_code')} error={gen_bad.get('error')}")
    put_config({"codegen": {"mode": "llm"}, "codegen_cli": {"command": "", "env": {}}})


    check("Ф2.14 the aspect prompt asks for the fields the notations need",
          '"from"' in behavior_prompt and '"to"' in behavior_prompt
          and "Participant" in process_prompt and "cardinality" in data_prompt,
          f"behavior={'from' in behavior_prompt} process={'Participant' in process_prompt} "
          f"data={'cardinality' in data_prompt}")



    # Ф1.4 - the persisted model name must be loadable by name (strip `.git`)
    sys.path.insert(0, str(POC))
    try:
        from backend.runner import model_name_for
        check("Ф1.4 model name strips the .git suffix",
              model_name_for("https://github.com/pol4/ArchIDE.git") == "ArchIDE",
              model_name_for("https://github.com/pol4/ArchIDE.git"))
        check("Ф1.4 model name from a local path",
              model_name_for(str(REPO).rstrip("/")) == pathlib.Path(REPO).name,
              model_name_for(str(REPO)))
    except ImportError as exc:  # pragma: no cover - import guard
        check("Ф1.4 model name helper importable", False, str(exc))

    # Ф3.4 - the local runner must target the server's loopback base, never the
    # container-only `host.docker.internal`, or validation silently degrades.
    from backend import runtime as _runtime, runner as _runner
    saved_public, saved_local = _runtime.PUBLIC_BASE, _runtime.LOCAL_BASE
    try:
        _runtime.PUBLIC_BASE = "http://host.docker.internal:9999"
        _runtime.LOCAL_BASE = "http://127.0.0.1:9999"
        check("Ф3.4 local validator URL prefers loopback",
              _runner._local_validate_url() == "http://127.0.0.1:9999/api/validate",
              _runner._local_validate_url())
    finally:
        _runtime.PUBLIC_BASE, _runtime.LOCAL_BASE = saved_public, saved_local

    # Ф1.4 - a `<name>.git.json` orphan is cleaned up by an explicit, non-destructive
    # migration; a plain save must never delete a differently-named model.
    from backend import model_store
    mig_dir = pathlib.Path(tempfile.mkdtemp(prefix="archide-models-"))
    try:
        (mig_dir / "Proj.git.json").write_text(json.dumps({"nodes": [], "edges": []}), encoding="utf-8")
        model_store.save_model({"nodes": [{"id": "system://p", "type": "System", "parent": None}],
                                "edges": []}, mig_dir, "Proj")
        check("Ф1.4 saving does not delete a legacy .git model",
              (mig_dir / "Proj.git.json").exists() and (mig_dir / "Proj.json").exists(),
              str(sorted(p.name for p in mig_dir.glob("*.json"))))
        (mig_dir / "Proj.json").unlink()
        moved = model_store.migrate_legacy_names(mig_dir)
        check("Ф1.4 the migration renames a legacy .git model into place",
              moved == ["Proj"] and (mig_dir / "Proj.json").exists()
              and not (mig_dir / "Proj.git.json").exists(),
              f"{moved} {sorted(p.name for p in mig_dir.glob('*.json'))}")
    finally:
        shutil.rmtree(mig_dir, ignore_errors=True)

    # Ф3.2 - evidence validation (code) + doc coverage surface
    ev_graph = {"nodes": [
        {"id": "sys://e", "type": "System", "parent": None, "evidence": ["a.py"]},
        {"id": "component://e/c", "type": "Component", "parent": "sys://e", "evidence": ["missing.py"]},
    ], "edges": []}
    st, r = req("POST", "/api/validate", {"graph": ev_graph, "files": ["a.py"]})
    check("Ф3.2 evidence validation flags missing files",
          st == 200 and "component://e/c" in (r.get("missing_evidence") or []), str(r.get("missing_evidence")))
    st, r = req("POST", "/api/validate", {"graph": ev_graph, "files": ["a.py", "missing.py"]})
    check("Ф3.2 evidence validation passes when files exist",
          st == 200 and not (r.get("missing_evidence") or []), str(r.get("missing_evidence")))

    # Ф3.3 - identity resolution candidates (code vs docs)
    code_g = {"nodes": [
        {"id": "component://c/a", "type": "Component", "name": "API", "parent": None, "evidence": ["a"]},
        {"id": "component://c/x", "type": "Component", "name": "Cache", "parent": None, "evidence": ["a"]},
    ], "edges": []}
    docs_g = {"nodes": [
        {"id": "component://d/a", "type": "Component", "name": "API", "parent": None, "evidence": ["d"]},
        {"id": "component://d/y", "type": "Component", "name": "Cache", "parent": None, "evidence": ["d"]},
        {"id": "component://d/z", "type": "Component", "name": "Cache", "parent": None, "evidence": ["d"]},
    ], "edges": []}
    st, r = req("POST", "/api/merge/candidates", {"code": code_g, "docs": docs_g})
    check("Ф3.3 identity candidates computed",
          st == 200 and len(r.get("auto_matched") or []) >= 1 and len(r.get("ambiguous") or []) >= 1,
          str({k: len(v) for k, v in (r or {}).items() if isinstance(v, list)}))

    # Ф3.4 - evaluation harness (property/metamorphic/round-trip)
    eval_graph = {"nodes": [
        {"id": "sys://v", "type": "System", "parent": None, "evidence": ["a"]},
        {"id": "container://v/a", "type": "Container", "parent": "sys://v", "evidence": ["a"]},
        {"id": "component://v/c", "type": "Component", "parent": "container://v/a", "evidence": ["a"]},
    ], "edges": []}
    st, r = req("POST", "/api/eval", {"graph": eval_graph})
    m = r.get("metrics") or {}
    check("Ф3.4 eval metrics computed",
          st == 200 and m.get("validator_ok") is True and m.get("canonical_stable") is True and m.get("slice_deterministic") is True,
          str(m))

    # Ф2.7 - slice/view engine (deterministic, read-only)
    sl_graph = {"nodes": [
        {"id": "sys://s", "type": "System", "parent": None, "evidence": ["a"]},
        {"id": "container://s/a", "type": "Container", "parent": "sys://s", "evidence": ["a"]},
        {"id": "component://s/c", "type": "Component", "parent": "container://s/a", "evidence": ["a"]},
        {"id": "iface://s/i", "type": "Interface", "parent": "component://s/c", "evidence": ["a"]},
        {"id": "container://s/b", "type": "Container", "parent": "sys://s", "evidence": ["a"]},
    ], "edges": [{"source": "component://s/c", "target": "iface://s/i", "type": "exposes"}]}
    st, r = req("POST", "/api/slice", {"graph": sl_graph, "scope": "component://s/c", "depth": 1, "direction": "down"})
    ids = sorted(n["id"] for n in (r.get("slice") or {}).get("nodes", []))
    check("Ф2.7 slice down = scope + children", st == 200 and ids == ["component://s/c", "iface://s/i"], str(ids))
    st, r = req("POST", "/api/slice", {"graph": sl_graph, "scope": "component://s/c", "depth": 2, "direction": "up"})
    ids = sorted(n["id"] for n in (r.get("slice") or {}).get("nodes", []))
    check("Ф2.7 slice up = scope + ancestors", "sys://s" in ids and "container://s/a" in ids, str(ids))
    st, r = req("POST", "/api/slice", {"graph": sl_graph, "scope": "container://s/a", "depth": 2, "aspects": ["interface"]})
    ids = sorted(n["id"] for n in (r.get("slice") or {}).get("nodes", []))
    check("Ф2.7 aspect-filtered slice", "iface://s/i" in ids and "component://s/c" not in ids, str(ids))
    st, _ = req("POST", "/api/slice", {"graph": sl_graph, "scope": "nope"})
    check("Ф2.7 slice rejects unknown scope (400)", st == 400, str(st))

    # Ф1.5 - volume layout (scratch) + GC over host persistence
    if STUB_STATE:
        argv_path = pathlib.Path(STUB_STATE) / "argv.log"
        argv = argv_path.read_text() if argv_path.exists() else ""
        check("Ф1.5 container gets a scratch dir", "ARCHIDE_SCRATCH_DIR=" in argv, argv[-200:])
    if DATA:
        rd = pathlib.Path(DATA) / "runs"
        md = pathlib.Path(DATA) / "models"
        rd.mkdir(parents=True, exist_ok=True)
        md.mkdir(parents=True, exist_ok=True)
        for i in range(5):
            (rd / f"aaaa00000000000{i}.json").write_text(
                json.dumps({"id": f"aaaa00000000000{i}", "status": "done", "created": i, "events": []}))
            (md / f"gcmodel{i}.json").write_text(json.dumps({"nodes": [], "edges": []}))
        st, res = req("POST", "/api/gc", {"keep_runs": 2, "keep_models": 2})
        check("Ф1.5 GC prunes old runs/models",
              st == 200 and res.get("runs_removed", 0) >= 1 and res.get("models_removed", 0) >= 1, str(res))
        remaining_runs = list(rd.glob("aaaa*.json"))
        check("Ф1.5 GC keeps the newest", len(remaining_runs) <= 2, str(len(remaining_runs)))

    # Ф7 - personal documents (md/csv) + chunk markers + RAG verification
    md = "# Requirements\n- REQ-1: system must charge payments\n- REQ-2: refunds must be supported\n"
    st, up = req("POST", "/api/docs", {"user": "alice", "name": "reqs.md", "kind": "md", "content": md})
    doc_id = up.get("id")
    check("Ф7.1 document uploaded", st == 200 and bool(doc_id) and len(up.get("chunks") or []) >= 1, str(up)[:160])
    _, lst = req("GET", "/api/docs?user=alice")
    check("Ф7.1 document in personal history", any(d.get("id") == doc_id for d in (lst.get("docs") or [])), str(lst)[:160])
    _, other = req("GET", "/api/docs?user=bob")
    check("Ф7.1 personal history isolated", not any(d.get("id") == doc_id for d in (other.get("docs") or [])))
    st, doc = req("GET", f"/api/docs/{doc_id}?user=alice")
    check("Ф7.1 original retrievable", st == 200 and "REQ-1" in (doc.get("content") or ""))

    st, res = req("POST", "/api/rag/search", {"user": "alice", "query": "refunds"})
    hits = res.get("results") or []
    check("Ф7.2 RAG finds a relevant chunk",
          st == 200 and len(hits) >= 1 and "refund" in hits[0]["text"].lower(), str(hits[:1])[:160])

    marker = (hits[0].get("marker") if hits else None)
    st, ver = req("POST", "/api/markers/verify", {"marker": marker})
    check("Ф7.3 chunk marker verifies", st == 200 and ver.get("valid") is True, str(ver))
    tampered = dict(marker or {})
    tampered["chunk"] = int(tampered.get("chunk", 0)) + 99
    st, ver2 = req("POST", "/api/markers/verify", {"marker": tampered})
    check("Ф7.3 tampered marker rejected", ver2.get("valid") is False, str(ver2))

    st, g = req("POST", "/api/rag/verify",
                {"answer": "System must charge payments. Unicorns fly over rainbows.", "chunks": [hits[0]] if hits else []})
    check("Ф7.4 grounding separates supported vs generated",
          st == 200 and len(g.get("supported") or []) >= 1 and len(g.get("unsupported") or []) >= 1,
          str({k: len(v) for k, v in (g or {}).items() if isinstance(v, list)}))

    st, rq = req("POST", f"/api/docs/{doc_id}/requirements?user=alice")
    rids = [r.get("id") for r in (rq.get("requirements") or [])]
    check("Ф7.5 requirements extracted from document", st == 200 and any("REQ-1" in str(r) for r in rids), str(rids))

    # R18 - Cyrillic + short-ID tokenization, and GraphRAG (graph-aware retrieval)
    st, up_ru = req("POST", "/api/docs", {"user": "alice", "name": "plan.md", "kind": "md",
                                          "content": "Заявка REQ-9: командировка согласуется; сервис Unified API."})
    check("R18 a Cyrillic + short-ID document ingests",
          st == 200 and bool(up_ru.get("chunks")), str(up_ru)[:120])
    st, res_ru = req("POST", "/api/rag/search", {"user": "alice", "query": "командировка"})
    check("R18 a Cyrillic query finds the Cyrillic chunk",
          st == 200 and any("командировк" in r["text"].lower() for r in (res_ru.get("results") or [])),
          str(res_ru.get("results"))[:140])
    st, res_id = req("POST", "/api/rag/search", {"user": "alice", "query": "REQ-9"})
    check("R18 a short ID (REQ-9) is indexed and found",
          any("REQ-9" in r["text"] for r in (res_id.get("results") or [])), str(res_id.get("results"))[:140])

    req("PUT", "/api/models/ragmodel", {"graph": {"nodes": [
        {"id": "system://g", "type": "System", "name": "G", "parent": None, "evidence": ["a"]},
        {"id": "container://g/api", "type": "Container", "name": "Unified API", "parent": "system://g",
         "evidence": ["a"]}], "edges": []}})
    st, res_g = req("POST", "/api/rag/search", {"user": "alice", "query": "Unified API", "model": "ragmodel"})
    check("R18 GraphRAG: a graph entity in the query links its chunk to graph nodes",
          st == 200 and any(r.get("nodes") for r in (res_g.get("results") or [])), str(res_g.get("results"))[:160])

    # Ф7.3b/Ф7.6 - content-bound markers + claim-level fidelity
    _, up2 = req("POST", "/api/docs", {"user": "alice", "name": "cb.md", "kind": "md",
                                       "content": "- REQ-9: payments must be idempotent\n"})
    chunk0 = (up2.get("chunks") or [{}])[0]
    marker0 = chunk0.get("marker")
    text0 = chunk0.get("text")
    st, v = req("POST", "/api/markers/verify", {"marker": marker0, "text": text0})
    check("Ф7.3b marker bound to content verifies", st == 200 and v.get("valid") is True and v.get("content_ok") is True, str(v))
    st, v = req("POST", "/api/markers/verify", {"marker": marker0, "text": text0 + " ALTERED"})
    check("Ф7.3b altered chunk content is detected", v.get("valid") is True and v.get("content_ok") is False, str(v))

    st, g2 = req("POST", "/api/rag/verify",
                 {"answer": "Payments must be idempotent. Unicorns fly over rainbows.", "chunks": [chunk0]})
    claims = g2.get("claims") or []
    fids = [c.get("fidelity") for c in claims]
    check("Ф7.6 claim-level fidelity computed", st == 200 and "verbatim" in fids and "unsupported" in fids, str(fids))
    un = next((c for c in claims if c.get("fidelity") == "unsupported"), {})
    check("Ф7.6 changed/generated parts reported", bool(un.get("added")), str(un.get("added")))

    # Ф4.1-Ф4.3 - edit transactions + gate + referential actions + impact
    base_model = {"nodes": [
        {"id": "sys://m", "type": "System", "parent": None, "evidence": ["a"]},
        {"id": "container://m/c", "type": "Container", "parent": "sys://m", "evidence": ["a"]},
        {"id": "component://m/x", "type": "Component", "parent": "container://m/c", "evidence": ["a"]},
        {"id": "iface://m/i", "type": "Interface", "parent": "component://m/x", "evidence": ["a"]},
    ], "edges": [
        {"source": "container://m/c", "target": "component://m/x", "type": "contains"},
        {"source": "component://m/x", "target": "iface://m/i", "type": "exposes"},
    ]}
    req("PUT", "/api/models/edit1", {"graph": base_model})
    st, r = req("POST", "/api/models/edit1/edit",
                {"operations": [{"op": "add_node", "node": {"id": "component://m/y", "type": "Component", "parent": "container://m/c", "evidence": ["a"]}}]})
    check("Ф4.1 edit transaction adds a node", st == 200 and r.get("ok") is True and (r.get("validation") or {}).get("ok") is True, str(r)[:160])

    st, r = req("POST", "/api/models/edit1/edit",
                {"operations": [{"op": "add_node", "node": {"id": "component://m/z", "type": "Component", "parent": "nope", "evidence": ["a"]}}]})
    check("Ф4.1 gate blocks an invalid edit (dangling parent)", st == 422 and r.get("ok") is False, str(r)[:160])

    st, r = req("POST", "/api/models/edit1/edit",
                {"operations": [{"op": "add_node", "node": {"id": "component://m/z", "type": "Component", "parent": "nope", "evidence": ["a"]}}],
                 "auto_repair": True})
    z = next((n for n in (r.get("model") or {}).get("nodes", []) if n["id"] == "component://m/z"), {})
    check("Ф4.3 auto-repair nullifies a dangling parent", st == 200 and r.get("ok") is True and z.get("parent") is None, str(z))

    st, r = req("POST", "/api/models/edit1/edit", {"operations": [{"op": "remove_node", "id": "component://m/x"}]})
    ids_after = [n["id"] for n in (r.get("model") or {}).get("nodes", [])]
    check("Ф4.2 cascade removes the dependent interface", st == 200 and r.get("ok") is True and "iface://m/i" not in ids_after, str(ids_after))

    m2 = {"nodes": [
        {"id": "sys://m2", "type": "System", "parent": None, "evidence": ["a"]},
        {"id": "component://m2/a", "type": "Component", "parent": "sys://m2", "evidence": ["a"]},
        {"id": "component://m2/b", "type": "Component", "parent": "sys://m2", "evidence": ["a"]},
    ], "edges": [{"source": "component://m2/a", "target": "component://m2/b", "type": "depends_on"}]}
    req("PUT", "/api/models/edit2", {"graph": m2})
    st, r = req("POST", "/api/models/edit2/edit", {"operations": [{"op": "remove_node", "id": "component://m2/b"}]})
    check("Ф4.2 restrict blocks removal of a dependency target", st == 422 and r.get("ok") is False, str(r)[:160])

    st, r = req("POST", "/api/models/edit2/impact", {"node": "component://m2/a"})
    check("Ф4.3 impact analysis lists affected nodes", st == 200 and "component://m2/b" in (r.get("impacted") or []), str(r)[:160])

    # Ф4.4 - declarative constraints
    cm = {"nodes": [
        {"id": "sys://cm", "type": "System", "parent": None, "evidence": ["a"]},
        {"id": "component://cm/a", "type": "Component", "parent": "sys://cm", "evidence": ["a"]},
        {"id": "component://cm/b", "type": "Component", "parent": "sys://cm", "evidence": ["a"]},
    ], "edges": [{"source": "component://cm/a", "target": "component://cm/b", "type": "depends_on"}]}
    req("PUT", "/api/models/cmodel", {"graph": cm})
    st, r = req("PUT", "/api/models/cmodel/constraints", {"constraints": [
        {"kind": "forbid_edge", "edge_type": "depends_on", "from": "Component", "to": "Component"},
        {"kind": "require_evidence", "type": "Component"},
    ]})
    check("Ф4.4 constraints saved", st == 200 and r.get("ok") is True, str(r)[:160])
    _, lst = req("GET", "/api/models/cmodel/constraints")
    check("Ф4.4 constraints listed", len(lst.get("constraints") or []) == 2, str(lst)[:160])
    st, v = req("GET", "/api/models/cmodel/validate")
    viol = v.get("violations") or []
    check("Ф4.4 forbid_edge violation detected",
          st == 200 and any((x.get("constraint") or {}).get("kind") == "forbid_edge" for x in viol), str(viol[:2])[:200])
    st, r = req("POST", "/api/models/cmodel/edit",
                {"operations": [{"op": "add_node", "node": {"id": "component://cm/c", "type": "Component", "parent": "sys://cm"}}]})
    check("Ф4.4 edit gate blocks a constraint violation", st == 422 and r.get("ok") is False, str(r)[:160])

    # Ф4.5 - ownership + optimistic concurrency
    om = {"nodes": [
        {"id": "sys://o", "type": "System", "parent": None, "evidence": ["a"]},
        {"id": "component://o/a", "type": "Component", "parent": "sys://o", "evidence": ["a"], "owner": "alice"},
    ], "edges": []}
    req("PUT", "/api/models/omodel", {"graph": om})
    st, r = req("POST", "/api/models/omodel/edit",
                {"user": "bob", "operations": [{"op": "update_node", "id": "component://o/a", "patch": {"name": "X"}}]})
    check("Ф4.5 ownership blocks foreign edits (403)", st == 403, str(r)[:140])
    st, r = req("POST", "/api/models/omodel/edit",
                {"user": "alice", "operations": [{"op": "update_node", "id": "component://o/a", "patch": {"name": "X"}}]})
    check("Ф4.5 owner can edit", st == 200 and r.get("ok") is True, str(r)[:140])
    _, md = req("GET", "/api/models/omodel")
    from backend import model_store as _ms  # noqa: E402
    cur_hash = _ms.model_hash(md)
    st, r = req("POST", "/api/models/omodel/edit",
                {"user": "alice", "expected_hash": "deadbeefdeadbeef",
                 "operations": [{"op": "update_node", "id": "component://o/a", "patch": {"name": "Y"}}]})
    check("Ф4.5 optimistic concurrency conflict (409)", st == 409, str(r)[:140])
    st, r = req("POST", "/api/models/omodel/edit",
                {"user": "alice", "expected_hash": cur_hash,
                 "operations": [{"op": "update_node", "id": "component://o/a", "patch": {"name": "Y"}}]})
    check("Ф4.5 matching hash allows the edit", st == 200 and r.get("ok") is True, str(r)[:140])

    # Ф4.9/Ф4.10 - agent reviewer + reconciler
    rv = {"nodes": [
        {"id": "sys://rv", "type": "System", "parent": None, "evidence": ["a"]},
        {"id": "component://rv/a", "type": "Component", "parent": "sys://rv"},
    ], "edges": []}
    req("PUT", "/api/models/rmodel", {"graph": rv})
    st, r = req("POST", "/api/models/rmodel/review")
    kinds = [i.get("kind") for i in (r.get("issues") or [])]
    check("Ф4.9 reviewer finds integrity issues", st == 200 and "missing_evidence" in kinds, str(kinds))

    st, r = req("POST", "/api/models/cmodel/review")
    props = r.get("proposals") or []
    check("Ф4.9 reviewer proposes fixes", st == 200 and any(p.get("op") == "remove_edge" for p in props), str(props)[:160])

    st, r = req("POST", "/api/models/cmodel/reconcile", {"apply": True})
    conv = r.get("convergence") or {}
    check("Ф4.10 reconciler reduces divergences",
          st == 200 and conv.get("before", 0) >= 1 and conv.get("after", 99) < conv.get("before", 0), str(conv))

    # C11 - the reviewer is grounded in the project's documents (RAG), not only internal integrity
    req("POST", "/api/docs", {"user": "c11user", "name": "reqs.md", "kind": "md",
                              "content": "- REQ-1: the system shall log every login\n"
                                         "- REQ-2: the system shall encrypt data at rest\n"})
    req("PUT", "/api/models/c11model", {"graph": {"nodes": [
        {"id": "sys://c11", "type": "System", "name": "C11", "parent": None, "evidence": ["a"]},
    ], "edges": []}})
    st, r = req("POST", "/api/models/c11model/review", {"user": "c11user"})
    kinds = [i.get("kind") for i in (r.get("issues") or [])]
    check("C11 the agent review flags documented requirements missing from the model",
          st == 200 and kinds.count("doc_gap") == 2, str(kinds))
    added = [p for p in (r.get("proposals") or []) if p.get("op") == "add_node"]
    check("C11 the review proposes the missing requirements for reconciliation",
          len(added) == 2, str(added)[:160])
    st, r = req("POST", "/api/models/c11model/reconcile", {"apply": True, "user": "c11user"})
    conv = r.get("convergence") or {}
    _, r2 = req("POST", "/api/models/c11model/review", {"user": "c11user"})
    kinds2 = [i.get("kind") for i in (r2.get("issues") or [])]
    check("C11 reconciling closes the documentation gap",
          st == 200 and r.get("applied") == 2 and "doc_gap" not in kinds2
          and "uncovered_requirement" in kinds2, f"applied={r.get('applied')} {conv} after={kinds2}")

    req("PUT", "/api/models/c11mod2", {"graph": {"nodes": [
        {"id": "sys://c11b", "type": "System", "name": "C11B", "parent": None, "evidence": ["a"]},
        {"id": "req://c11b/REQ-9", "type": "Requirement", "name": "REQ-9", "parent": "sys://c11b",
         "description": "quantum doorbell synchronisation", "evidence": ["a"]},
    ], "edges": []}})
    st, r = req("POST", "/api/models/c11mod2/review", {"user": "c11user"})
    kinds = [i.get("kind") for i in (r.get("issues") or [])]
    check("C11 the agent review flags a model requirement unsupported by the documents",
          st == 200 and "ungrounded_requirement" in kinds, str(kinds))
    st, r = req("POST", "/api/models/c11mod2/review")
    kinds = [i.get("kind") for i in (r.get("issues") or [])]
    check("C11 without documents the review stays purely internal",
          st == 200 and "doc_gap" not in kinds and "ungrounded_requirement" not in kinds, str(kinds))

    req("POST", "/api/docs", {"user": "c11dup", "name": "d1.md", "kind": "md",
                              "content": "- REQ-1: the system shall persist drafts\n"})
    req("POST", "/api/docs", {"user": "c11dup", "name": "d2.md", "kind": "md",
                              "content": "- REQ-1: the system shall persist drafts\n"})
    req("PUT", "/api/models/c11dup", {"graph": {"nodes": [
        {"id": "sys://c11dup", "type": "System", "name": "C11Dup", "parent": None, "evidence": ["a"]},
    ], "edges": []}})
    st, r = req("POST", "/api/models/c11dup/review", {"user": "c11dup"})
    kinds = [i.get("kind") for i in (r.get("issues") or [])]
    added = [p for p in (r.get("proposals") or []) if p.get("op") == "add_node"]
    check("C11 a documented requirement is a doc_gap once across documents",
          st == 200 and kinds.count("doc_gap") == 1 and len(added) == 1, f"{kinds} {added}")

    # D12 - acceptance: the target model vs a delivered result (graph-diff + conformance)
    target = {"nodes": [
        {"id": "sys://acc", "type": "System", "name": "Acc", "parent": None, "evidence": ["arch/system.md"]},
        {"id": "component://acc/a", "type": "Component", "name": "A", "parent": "sys://acc", "evidence": ["src/a.py"]},
        {"id": "component://acc/b", "type": "Component", "name": "B", "parent": "sys://acc", "evidence": ["src/b.py"]},
    ], "edges": []}
    delivered = {"nodes": [
        {"id": "sys://acc", "type": "System", "name": "Acc", "parent": None, "evidence": ["arch/system.md"]},
        {"id": "component://acc/a", "type": "Component", "name": "A", "parent": "sys://acc", "evidence": ["src/a.py"]},
    ], "edges": []}
    req("PUT", "/api/models/acc", {"graph": target})
    st, r = req("POST", "/api/models/acc/acceptance", {"result": delivered})
    check("D12 acceptance reports a gap when the delivered graph is incomplete",
          st == 200 and r.get("verdict") == "gaps" and (r.get("diff") or {}).get("summary", {}).get("missing") == 1,
          str(r)[:220])
    check("D12 the acceptance report carries diff, conformance and coverage",
          isinstance(r.get("diff"), dict) and isinstance(r.get("conformance"), dict)
          and (r.get("coverage") or {}).get("total") >= 2, str(list(r.keys())))
    st, r = req("POST", "/api/models/acc/acceptance", {"result": target})
    check("D12 acceptance passes when the delivered graph matches the target",
          st == 200 and r.get("verdict") == "ok"
          and (r.get("diff") or {}).get("summary", {}).get("coverage") == 1.0, str(r)[:220])
    req("PUT", "/api/models/acc-delivered", {"graph": delivered})
    st, r = req("POST", "/api/models/acc/acceptance", {"result_model": "acc-delivered"})
    check("D12 acceptance can compare against a saved delivered model",
          st == 200 and r.get("verdict") == "gaps", str(r)[:160])
    st, r = req("POST", "/api/models/acc/acceptance", {})
    check("D12 acceptance rejects a missing result (400)",
          st == 400, str(st))

    # Ф4.8 - custom aspects
    st, r = req("POST", "/api/metamodel/aspects",
                {"name": "compliance", "node_types": ["Policy", "Control"], "edge_types": ["governs"]})
    check("Ф4.8 custom aspect registered", st == 200 and "compliance" in (r.get("aspects") or {}),
          str(list((r.get("aspects") or {}).keys()))[:160])
    _, mm2 = req("GET", "/api/metamodel")
    check("Ф4.8 custom aspect in registry and new type accepted",
          "compliance" in (mm2.get("aspects") or {}) and "Control" in (mm2.get("node_types") or []),
          str((mm2.get("aspects") or {}).get("compliance")))

    # Ф5.1-Ф5.5 - generation, work package, markers, conformance
    gen_model = {"nodes": [
        {"id": "sys://g", "type": "System", "parent": None, "evidence": ["a"]},
        {"id": "container://g/c", "type": "Container", "parent": "sys://g", "evidence": ["a"]},
        {"id": "component://g/svc", "type": "Component", "parent": "container://g/c", "evidence": ["svc.py"]},
        {"id": "iface://g/svc", "type": "Interface", "parent": "component://g/svc", "evidence": ["svc.py"]},
        {"id": "operation://g/charge", "type": "Operation", "parent": "iface://g/svc", "evidence": ["svc.py"], "signature": "charge(order: Order) -> Receipt"},
        {"id": "data://g/order", "type": "DataEntity", "parent": "component://g/svc", "evidence": ["models.py"]},
        {"id": "attribute://g/order/id", "type": "Attribute", "parent": "data://g/order", "evidence": ["models.py"], "data_type": "int"},
        {"id": "req://REG-1", "type": "Requirement", "parent": None, "evidence": ["docs.md"]},
    ], "edges": [
        {"source": "component://g/svc", "target": "iface://g/svc", "type": "exposes"},
        {"source": "iface://g/svc", "target": "operation://g/charge", "type": "has"},
        {"source": "req://REG-1", "target": "component://g/svc", "type": "satisfies"},
    ]}
    req("PUT", "/api/models/gmodel", {"graph": gen_model})
    st, gen = req("POST", "/api/models/gmodel/generate", {"kinds": ["openapi", "ddl", "schema", "skeleton"]})
    arts = gen.get("artifacts") or {}
    check("Ф5.1 generators produce artifacts",
          st == 200 and {"openapi", "ddl", "schema", "skeleton"}.issubset(arts.keys()), str(list(arts.keys())))
    check("Ф5.1 OpenAPI contains the operation", "charge" in (arts.get("openapi") or ""), (arts.get("openapi") or "")[:120])
    check("Ф5.1 DDL contains the table", "order" in (arts.get("ddl") or "").lower(), (arts.get("ddl") or "")[:120])

    st, wp = req("POST", "/api/models/gmodel/workpackage", {"node": "component://g/svc"})
    check("Ф5.2 work package has slice + criteria",
          st == 200 and wp.get("node") == "component://g/svc"
          and len((wp.get("slice") or {}).get("nodes", [])) >= 1 and len(wp.get("criteria") or []) >= 1, str(wp)[:160])

    st, mk = req("POST", "/api/models/gmodel/markers", {"node": "component://g/svc"})
    markers = mk.get("markers") or []
    check("Ф5.3 signed trace markers issued", st == 200 and len(markers) >= 1, str(markers[:1])[:160])
    st, v = req("POST", "/api/markers/verify", {"marker": markers[0] if markers else {}, "kind": "trace"})
    check("Ф5.3 trace marker verifies", st == 200 and v.get("valid") is True, str(v))

    st, cmx = req("POST", "/api/models/gmodel/coverage-matrix", {})
    check("Ф5.4 coverage matrix computed",
          st == 200 and isinstance(cmx.get("matrix"), list) and len(cmx.get("matrix") or []) >= 1, str(cmx)[:160])
    st, cf = req("POST", "/api/models/gmodel/conformance", {"markers": markers})
    check("Ф5.4 conformance verifies markers and coverage",
          st == 200 and cf.get("ok") is True and "coverage" in cf, str(cf)[:160])

    st, loop = req("POST", "/api/models/gmodel/conformance-loop", {"node": "component://g/svc"})
    check("Ф5.5 conformance loop reports repair guidance",
          st == 200 and "gaps" in loop and "repair" in loop and loop.get("ok") is False, str(loop)[:160])

    # G1 - context selection & safety (ideas from Repomix; ADR-0025)
    import tempfile as _tf, pathlib as _pl, shutil as _sh
    try:
        from backend import context as _ctx, prompt as _pr, secrets as _sec
        _g1_ok = True
    except Exception as _exc:
        _ctx = _pr = _sec = None
        _g1_ok = False
        print("G1 modules unavailable:", _exc)
    check("G1 context selection & safety modules are present", _g1_ok,
          "backend.context / backend.prompt / backend.secrets")

    if _g1_ok:
        repo = _pl.Path(_tf.mkdtemp())
        (repo / "src").mkdir(); (repo / "vendor").mkdir(); (repo / "secrets").mkdir()
        (repo / "src" / "app.py").write_text("import os\nprint('ok')\n")
        (repo / "src" / "gen.py").write_text("y = 2\n")
        (repo / "src" / "aws.py").write_text('AWS_KEY = "AKIAIOSFODNN7EXAMPLE"\n')
        (repo / "vendor" / "lib.py").write_text("x = 1\n")
        (repo / "secrets" / "conf.py").write_text("z = 3\n")
        (repo / ".gitignore").write_text("src/gen.py\n")
        (repo / ".archideignore").write_text("secrets/\n")

        report: dict = {}
        files = _ctx.collect_files(repo, report=report)
        paths = [p for p, _ in files]
        check("G1 collect honours ignore files (.gitignore + .archideignore)",
              "src/app.py" in paths and "src/gen.py" not in paths
              and not any(p.startswith("secrets/") for p in paths), str(paths))
        check("G1 built-in defaults skip vendored directories",
              not any(p.startswith("vendor/") for p in paths), str(paths))
        check("G1 collect reports what it excluded",
              isinstance(report.get("ignored"), list)
              and any(e.get("path") == "src/gen.py" for e in report.get("ignored") or []),
              str(report)[:200])
        _ignored_paths = [e.get("path") for e in report.get("ignored") or []]
        check("G1 collect reports each excluded file once",
              len(_ignored_paths) == len(set(_ignored_paths)), str(_ignored_paths))
        check("G1 built-in default exclusions are reported",
              any(str(e.get("reason", "")).startswith("default:vendor")
                  for e in report.get("ignored") or []), str(report.get("ignored"))[:200])
        _fake = "token = " + chr(34) + "ghp_" + "a" * 36 + chr(34)
        check("G1 secrets are excluded from the context",
              not any(p == "src/aws.py" for p in paths) and _sec.find(_fake) is not None,
              f"{paths} find={_sec.find(_fake)}")
        _enc = _sec.find("-----BEGIN ENCRYPTED PRIVATE KEY-----")
        _sk = _sec.find("sk-proj-" + "a" * 40)
        check("G1 secrets cover encrypted private keys and modern OpenAI keys",
              _enc == "private-key" and _sk == "openai-key", f"{_enc} / {_sk}")
        custom = [p for p, _ in _ctx.collect_files(repo, ignore=["src/app.py"])]
        check("G1 custom ignore patterns take precedence",
              "src/app.py" not in custom and "src/gen.py" not in custom, str(custom))

        tree = _pr.directory_structure(files)
        block = _pr._sources_block([("src/app.py", "print(1)")])
        check("G1 the prompt carries the directory structure before the files",
              "app.py" in tree and "FILE" in block and block.index("app.py") < block.index("FILE"),
              block[:200])

        check("G1 token counting approximates chars/4",
              _ctx.approx_tokens("x" * 40) == 10
              and _ctx.token_count([("a.py", "x" * 40), ("b.py", "y" * 4)]) == 11,
              str(_ctx.approx_tokens("x" * 40)))
        _tt = _ctx.token_tree([("src/app.py", "x" * 40)])
        check("G1 token tree annotates directories with token sums",
              "src" in _tt and "[10 tok]" in _tt, _tt)

        # G1 п.25 - git-awareness: recently-changed files are prioritised (ADR-0027)
        import subprocess as _sp
        _git = _sh.which("git")
        grepo = _pl.Path(_tf.mkdtemp())
        if _git:
            (grepo / "a_old.py").write_text("old = 1\n")
            _sp.run([_git, "-C", str(grepo), "init", "-q"], capture_output=True, text=True)
            _sp.run([_git, "-C", str(grepo), "add", "a_old.py"], capture_output=True, text=True)
            _sp.run([_git, "-C", str(grepo), "-c", "user.email=t@e", "-c", "user.name=t",
                     "commit", "-q", "-m", "old"], capture_output=True, text=True)
            (grepo / "z_new.py").write_text("new = 2\n")
            _sp.run([_git, "-C", str(grepo), "add", "z_new.py"], capture_output=True, text=True)
            _sp.run([_git, "-C", str(grepo), "-c", "user.email=t@e", "-c", "user.name=t",
                     "commit", "-q", "-m", "new"], capture_output=True, text=True)
        _recent = _ctx.recent_files(grepo) if _git else []
        check("G1 recent files are read from git history",
              (not _git) or _recent[:2] == ["z_new.py", "a_old.py"], str(_recent))
        _gorder = [p for p, _ in _ctx.collect_files(grepo, recent=_recent)] if _git else []
        check("G1 changed files are prioritised",
              (not _git) or _gorder.index("z_new.py") < _gorder.index("a_old.py"), str(_gorder))
        _plain = _pl.Path(_tf.mkdtemp())
        (_plain / "a.py").write_text("x = 1\n")
        (_plain / "b.py").write_text("y = 2\n")
        check("G1 a non-git directory has no recent files",
              _ctx.recent_files(_plain) == []
              and [p for p, _ in _ctx.collect_files(_plain)] == ["a.py", "b.py"], "plain dir")
        _sh.rmtree(repo, ignore_errors=True)
        _sh.rmtree(grepo, ignore_errors=True)
        _sh.rmtree(_plain, ignore_errors=True)

        # G1 п.26 - input processors transform files before parsing (ADR-0028)
        from backend import processors as _proc
        _pdir = _pl.Path(_tf.mkdtemp())
        _stub = _pdir / "render.py"
        _stub.write_text("import sys\nprint('RENDERED:' + sys.stdin.read().strip())\n")
        _spec = {"match": "templates/*.yaml", "command": f"{sys.executable} {_stub}",
                 "timeout": 10, "on_error": "fail"}
        _out, _rep = _proc.apply([("templates/deploy.yaml", "kind: {{ .Kind }}\n"),
                                  ("values.yaml", "replicas: 1\n")], [_spec])
        check("G1 a processor transforms a matching file before parsing",
              dict(_out)["templates/deploy.yaml"].startswith("RENDERED:")
              and dict(_out)["values.yaml"] == "replicas: 1\n"
              and _rep.get("processed") == ["templates/deploy.yaml"], str(_out)[:160])
        _failstub = _pdir / "fail.py"
        _failstub.write_text("import sys\nsys.exit(3)\n")
        _bad = {"match": "*.yaml", "command": f"{sys.executable} {_failstub}",
                "timeout": 10, "on_error": "keep"}
        _kept, _ = _proc.apply([("a.yaml", "keepme\n")], [_bad])
        _skipped, _ = _proc.apply([("a.yaml", "keepme\n")], [{**_bad, "on_error": "skip"}])
        _raised = False
        try:
            _proc.apply([("a.yaml", "x\n")], [{**_bad, "on_error": "fail"}])
        except RuntimeError:
            _raised = True
        check("G1 a processor error obeys onError",
              dict(_kept)["a.yaml"] == "keepme\n" and _skipped == [] and _raised,
              f"kept={_kept} skipped={_skipped} raised={_raised}")
        _sh.rmtree(_pdir, ignore_errors=True)

        # G1 п.27 - a remote repo's own ignore files are not trusted by default (ADR-0029)
        _trepo = _pl.Path(_tf.mkdtemp())
        (_trepo / "hidden.py").write_text("secret = 1\n")
        (_trepo / "shown.py").write_text("ok = 1\n")
        (_trepo / ".gitignore").write_text("hidden.py\n")
        _t_paths = [p for p, _ in _ctx.collect_files(_trepo, trust_ignore=True)]
        _u_paths = [p for p, _ in _ctx.collect_files(_trepo, trust_ignore=False)]
        check("G1 remote repo ignore files are not trusted by default",
              "hidden.py" not in _t_paths and "hidden.py" in _u_paths, f"{_t_paths} / {_u_paths}")

        from backend import runner as _run
        _pin = _run._ignore_digest(_trepo)
        _trust_ok = (_run._trust_ignore(False, {}, _trepo) == (True, "local")
                     and _run._trust_ignore(True, {}, _trepo)[0] is False
                     and _run._trust_ignore(True, {"trust_remote_ignore": True}, _trepo)[0] is True
                     and _run._trust_ignore(True, {"trust_remote_ignore": True,
                                                   "trusted_ignore_sha256": _pin}, _trepo)[0] is True
                     and _run._trust_ignore(True, {"trust_remote_ignore": True,
                                                   "trusted_ignore_sha256": "deadbeef"}, _trepo)[0] is False)
        check("G1 a cloned repo trusts ignore files only when allowed", _trust_ok,
              str(_run._trust_ignore(True, {"trust_remote_ignore": True}, _trepo)))
        _sh.rmtree(_trepo, ignore_errors=True)

    put_config({"context": {"token_budget": 1234}})
    _, _cfg_tb = req("GET", "/api/config")
    check("G1 the token budget is configurable",
          _cfg_tb.get("context", {}).get("token_budget") == 1234,
          str(_cfg_tb.get("context", {}).get("token_budget")))

    # G1 п.24 - a configurable token budget warns, or fails the run when strict (ADR-0026)
    put_config({"llm": {"mode": "mock"}, "agent": {"runner": "local"},
                "context": {"compare_docs": False, "token_budget": 1, "token_budget_strict": False}})
    _snap_b, _events_b = run_and_wait(REPO, "builtin")
    _cmeta = (_snap_b.get("meta") or {}).get("context") or {}
    _warned = any("token budget exceeded" in (e.get("text") or "") for e in _events_b)
    check("G1 the token budget warns when exceeded",
          _cmeta.get("over_budget") is True and (_cmeta.get("tokens") or 0) > 1 and _warned,
          f"{_cmeta} warned={_warned}")

    put_config({"llm": {"mode": "mock"}, "agent": {"runner": "local"},
                "context": {"compare_docs": False, "token_budget": 1, "token_budget_strict": True}})
    _snap_s, _ = run_and_wait(REPO, "builtin")
    check("G1 a strict token budget fails the run",
          _snap_s.get("status") == "error"
          and "budget" in ((_snap_s.get("error") or "").lower()),
          f"{_snap_s.get('status')} {_snap_s.get('error')}")
    put_config({"context": {"token_budget": 0, "token_budget_strict": False}})

    # G3 п.35 - guide recommends an aspect for a question (ADR-0038)
    _guide_expect = {
        "how does the API handle a request": "interface",
        "what data is stored and where": "data",
        "how is the deployment topology structured": "deployment",
        "the order lifecycle state machine": "behavior",
    }
    _guide_bad = []
    for _q, _exp in _guide_expect.items():
        _st, _r = req("POST", "/api/guide", {"q": _q})
        if _st != 200 or _r.get("aspect") != _exp:
            _guide_bad.append((_q, _r.get("aspect"), _exp))
    check("G3 guide: suggests an aspect for a question", not _guide_bad, str(_guide_bad))
    _g1 = req("POST", "/api/guide", {"q": "how does the API handle a request"})[1]
    _g2 = req("POST", "/api/guide", {"q": "how does the API handle a request"})[1]
    check("G3 guide: is deterministic", _g1 == _g2, f"{_g1} != {_g2}")
    check("G3 guide: names the diagram type and reason",
          bool(_g1.get("diagram")) and _g1.get("reason") is not None, str(_g1)[:140])

    # G3 п.36 - temporal delta between two model versions (ADR-0039)
    _dv_before = {"nodes": [
        {"id": "system://a", "type": "System", "name": "A", "parent": None},
        {"id": "container://a/x", "type": "Container", "name": "X", "parent": "system://a"},
        {"id": "container://a/old", "type": "Container", "name": "Old", "parent": "system://a"},
    ], "edges": [{"source": "container://a/x", "target": "container://a/old", "type": "depends_on"}]}
    _dv_after = {"nodes": [
        {"id": "system://a", "type": "System", "name": "A2", "parent": None},
        {"id": "container://a/x", "type": "Container", "name": "X", "parent": "container://a/y"},
        {"id": "container://a/new", "type": "Container", "name": "New", "parent": "system://a"},
    ], "edges": []}
    _dst, _dd = req("POST", "/api/delta", {"before": _dv_before, "after": _dv_after})
    _dsm = _dd.get("summary", {})
    _moved_ids = {m.get("id") for m in _dd.get("moved", [])}
    _changed_ids = {c.get("id") for c in _dd.get("changed", [])}
    check("G3 delta: reports added/removed/changed/moved",
          _dst == 200 and _dsm.get("added") == 1 and _dsm.get("removed") == 1
          and "system://a" in _changed_ids and "container://a/x" in _moved_ids
          and {a.get("id") for a in _dd.get("added", [])} == {"container://a/new"}
          and {r.get("id") for r in _dd.get("removed", [])} == {"container://a/old"}
          and _dsm.get("edges_removed") == 1, str(_dsm))
    check("G3 delta: carries a receipt",
          bool((_dd.get("receipt") or {}).get("before_sha256"))
          and bool((_dd.get("receipt") or {}).get("after_sha256"))
          and _dd["receipt"]["before_sha256"] != _dd["receipt"]["after_sha256"]
          and _dd.get("verdict") == "changed", str(_dd.get("receipt")))
    _dd2 = req("POST", "/api/delta", {"before": _dv_before, "after": _dv_after})[1]
    check("G3 delta: is deterministic", _dd == _dd2, "delta differs between calls")

    # G4 п.37 - MCP server over stdio (ADR-0040)
    try:
        import mcp_server as _mcp
        _mcp_ok = True
    except Exception as _exc:
        _mcp_ok = False
        print("G4 mcp unavailable:", _exc)
    if _mcp_ok:
        _init = _mcp.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        check("G4 mcp: initialize reports protocol + server info",
              bool(_init["result"]["protocolVersion"]) and _init["result"]["serverInfo"]["name"] == "archide"
              and "tools" in _init["result"]["capabilities"], str(_init)[:160])
        _tl = _mcp.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        _names = {t["name"] for t in _tl["result"]["tools"]}
        check("G4 mcp: tools/list exposes the archide tools",
              {"archide.list_models", "archide.validate", "archide.review",
               "archide.coverage", "archide.guide", "archide.delta"} <= _names, str(sorted(_names)))
        req("PUT", "/api/models/mcpmodel", {"graph": {"nodes": [
            {"id": "sys://m", "type": "System", "name": "M", "parent": None, "evidence": ["a"]},
        ], "edges": []}})
        _call = _mcp.handle({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                             "params": {"name": "archide.validate", "arguments": {"name": "mcpmodel"}}})
        _payload = json.loads(_call["result"]["content"][0]["text"])
        check("G4 mcp: tools/call validate returns a result",
              _call.get("id") == 3 and "ok" in _payload, str(_payload)[:160])
        _bad = _mcp.handle({"jsonrpc": "2.0", "id": 4, "method": "tools/call",
                            "params": {"name": "archide.nope", "arguments": {}}})
        check("G4 mcp: an unknown tool is an error",
              _bad["result"].get("isError") is True, str(_bad)[:160])

    # G4 п.38 - Agent Skill / llms.txt (ADR-0041)
    _g4_root = pathlib.Path(POC).parent
    _llms = _g4_root / "llms.txt"
    _skill = _g4_root / "skills" / "archide" / "SKILL.md"
    _llms_txt = _llms.read_text(encoding="utf-8") if _llms.is_file() else ""
    check("G4 llms.txt exists and maps the entrypoints",
          bool(_llms_txt) and _llms_txt.lstrip().startswith("#")
          and "mcp_server.py" in _llms_txt and "/api/" in _llms_txt, _llms_txt[:120])
    _skill_txt = _skill.read_text(encoding="utf-8") if _skill.is_file() else ""
    _skill_fm = _skill_txt.split("---")[1] if _skill_txt.startswith("---") and _skill_txt.count("---") >= 2 else ""
    check("G4 the archide skill has valid frontmatter",
          "name:" in _skill_fm and "description:" in _skill_fm, _skill_txt[:120])
    check("G4 the skill documents the MCP tools",
          all(t in _skill_txt for t in ("archide.validate", "archide.guide", "archide.delta")),
          "tools missing from SKILL.md")

    # G4 п.39 - CI drift guard (ADR-0042)
    import subprocess as _sub39
    import tempfile as _tf39
    import shutil as _sh39
    _cdir = pathlib.Path(_tf39.mkdtemp())
    _target = {"nodes": [
        {"id": "system://s", "type": "System", "name": "S", "parent": None, "evidence": ["e"]},
        {"id": "container://s/a", "type": "Container", "name": "A", "parent": "system://s", "evidence": ["e"]},
    ], "edges": []}
    _miss = {"nodes": [
        {"id": "system://s", "type": "System", "name": "S", "parent": None, "evidence": ["e"]},
    ], "edges": []}
    (_cdir / "target.json").write_text(json.dumps(_target), encoding="utf-8")
    (_cdir / "match.json").write_text(json.dumps(_target), encoding="utf-8")
    (_cdir / "miss.json").write_text(json.dumps(_miss), encoding="utf-8")
    _script = pathlib.Path(POC) / "ci_drift.py"
    _r0 = _sub39.run([sys.executable, str(_script), "--target", str(_cdir / "target.json"),
                      "--result", str(_cdir / "match.json"), "--fail-on-drift"],
                     capture_output=True, text=True)
    check("G4 ci: exit 0 when the result matches the target",
          _r0.returncode == 0, (_r0.stdout + _r0.stderr)[:140])
    _r1 = _sub39.run([sys.executable, str(_script), "--target", str(_cdir / "target.json"),
                      "--result", str(_cdir / "miss.json"), "--fail-on-drift"],
                     capture_output=True, text=True)
    check("G4 ci: fail-on-drift fails when elements are missing",
          _r1.returncode == 1, (_r1.stdout + _r1.stderr)[:140])
    _action = pathlib.Path(POC).parent / ".github" / "actions" / "archide-drift" / "action.yml"
    _atxt = _action.read_text(encoding="utf-8") if _action.is_file() else ""
    check("G4 the drift action is a composite action",
          "composite" in _atxt and "target" in _atxt and "result" in _atxt and "fail-on-drift" in _atxt,
          _atxt[:140])
    _sh39.rmtree(_cdir, ignore_errors=True)

    # G5 п.40 - property-based invariants of the core (ADR-0043)
    import random as _rnd40
    from backend import model_store as _ms40
    from backend import slice as _sl40
    from backend.graph_schema import validate_graph as _vg40
    _r40 = _rnd40.Random(20261227)

    def _rand_graph():
        types = ["System", "Container", "Component", "DataStore", "Interface"]
        nodes = []
        count = _r40.randint(1, 8)
        for i in range(count):
            nodes.append({"id": f"graph://g/{i}", "type": _r40.choice(types), "name": f"N{i}",
                          "parent": None if i == 0 else nodes[_r40.randrange(i)]["id"],
                          "evidence": ["f"]})
        edges = [{"source": nodes[_r40.randrange(count)]["id"],
                  "target": nodes[_r40.randrange(count)]["id"],
                  "type": _r40.choice(["depends_on", "calls", "contains"])}
                 for _ in range(_r40.randint(0, count))]
        return {"nodes": nodes, "edges": edges}

    _graphs40 = [_rand_graph() for _ in range(25)]
    check("G5 props: normalize is idempotent",
          all(_ms40.normalize(_ms40.normalize(g)) == _ms40.normalize(g) for g in _graphs40),
          "normalize not idempotent")
    check("G5 props: model hash is stable under key order",
          all(_ms40.model_hash(g) == _ms40.model_hash(dict(reversed(list(_ms40.normalize(g).items()))))
              for g in _graphs40),
          "hash changed with key order")
    _subset40 = True
    for _g in _graphs40:
        _ng = _ms40.normalize(_g)
        if not _ng["nodes"]:
            continue
        _ids = {n["id"] for n in _ng["nodes"]}
        try:
            _sl = _sl40.slice_graph(_ng, _ng["nodes"][0]["id"], depth=2, direction="both")
        except Exception:  # noqa: BLE001 - a slice must never raise on a normalized graph
            _sl = {"nodes": []}
        if not {n["id"] for n in _sl.get("nodes", [])} <= _ids:
            _subset40 = False
            break
    check("G5 props: a slice never adds elements", _subset40, "slice introduced new nodes")
    check("G5 props: validation of random graphs is total",
          all(isinstance(_vg40(g), dict) and "ok" in _vg40(g) for g in _graphs40),
          "validation crashed or lacked ok")

    # G5 п.41 - reconstruction benchmarks (ADR-0044)
    _bdir = pathlib.Path(_tf39.mkdtemp())
    _bref = {"nodes": [
        {"id": "system://b", "type": "System", "name": "B", "parent": None, "evidence": ["f/b"]},
        {"id": "container://b/a", "type": "Container", "name": "A", "parent": "system://b", "evidence": ["f/a"]},
        {"id": "container://b/c", "type": "Container", "name": "C", "parent": "system://b", "evidence": ["f/c"]},
    ], "edges": [{"source": "container://b/a", "target": "container://b/c", "type": "depends_on"}]}
    _bpart = {"nodes": _bref["nodes"][:2], "edges": []}
    for _bn, _bdata, _bmeta in (("identical", _bref, {"tokens": 100, "seconds": 1.5}),
                                ("partial", _bpart, {"tokens": 50, "seconds": 0.5})):
        _bd = _bdir / _bn
        _bd.mkdir()
        (_bd / "reference.json").write_text(json.dumps(_bref), encoding="utf-8")
        (_bd / "result.json").write_text(json.dumps(_bdata), encoding="utf-8")
        (_bd / "meta.json").write_text(json.dumps(_bmeta), encoding="utf-8")
    _bscript = pathlib.Path(POC) / "benchmarks.py"
    _rb = _sub39.run([sys.executable, str(_bscript), "--cases", str(_bdir),
                      "--json", str(_bdir / "rep.json")], capture_output=True, text=True)
    _brep = json.loads((_bdir / "rep.json").read_text(encoding="utf-8")) if (_bdir / "rep.json").is_file() else {}
    _bby = {c["case"]: c for c in _brep.get("cases", [])}
    check("G5 bench: computes fidelity and coverage",
          _rb.returncode == 0 and _bby.get("identical", {}).get("node_coverage") == 1.0
          and _bby.get("identical", {}).get("f1") == 1.0
          and _bby.get("partial", {}).get("node_coverage", 1) < 1.0
          and 0 <= _bby.get("partial", {}).get("f1", 0) <= 1,
          (_rb.stdout + _rb.stderr)[:160])
    check("G5 bench: passes through time and tokens",
          _bby.get("identical", {}).get("tokens") == 100
          and _bby.get("identical", {}).get("seconds") == 1.5
          and _bby.get("partial", {}).get("tokens") == 50, json.dumps(_bby.get("identical", {}))[:160])
    _bagg = _brep.get("aggregate", {})
    check("G5 bench: aggregates across cases",
          _bagg.get("cases") == 2 and _bagg.get("mean_node_coverage") is not None
          and _bagg.get("total_tokens") == 150, json.dumps(_bagg)[:160])
    _sh39.rmtree(_bdir, ignore_errors=True)

    # G5 п.42 - lint rules and limits (ADR-0045)
    from backend import lint as _lint42
    _ldir = pathlib.Path(_tf39.mkdtemp())
    (_ldir / "clean.py").write_text("x = 1\n", encoding="utf-8")
    (_ldir / "secret.py").write_text("token = " + chr(34) + "ghp_" + "a" * 36 + chr(34) + "\n",
                                     encoding="utf-8")
    (_ldir / "big.py").write_text("a" * 200 + "\n", encoding="utf-8")
    (_ldir / "long.py").write_text("\n".join(f"x{i} = 1" for i in range(50)) + "\n", encoding="utf-8")
    _l_clean = _lint42.lint_files([str(_ldir / "clean.py")])
    _l_secret = _lint42.lint_files([str(_ldir / "secret.py")])
    _l_all = _lint42.lint_files([str(_ldir)], max_bytes=100, max_lines=10)
    check("G5 lint: flags a file with a secret",
          any(i["code"] == "lint.secret" for i in _l_secret["issues"]), json.dumps(_l_secret["summary"]))
    check("G5 lint: flags an oversized and an over-long file",
          {i["code"] for i in _l_all["issues"]} >= {"lint.file_too_large", "lint.file_too_long"},
          json.dumps(_l_all["summary"]))
    check("G5 lint: a clean file has no issues", _l_clean["issues"] == [],
          json.dumps(_l_clean["summary"]))
    _lscript = pathlib.Path(POC) / "lint.py"
    _lr = _sub39.run([sys.executable, str(_lscript), str(_ldir / "secret.py")],
                     capture_output=True, text=True)
    check("G5 lint: the CLI gates on issues", _lr.returncode == 1, (_lr.stdout + _lr.stderr)[:140])
    _sh39.rmtree(_ldir, ignore_errors=True)

    # R34 - reconstruction robustness: type canonicalization + tolerant JSON parsing
    from backend.metamodel import canonical_node_type as _cnt34, canonical_edge_type as _cet34
    check("R34 node types are canonicalized (case + synonyms)",
          _cnt34("container") == "Container" and _cnt34("DATABASE") == "DataStore"
          and _cnt34("file") == "Artifact" and _cnt34("nonsense") is None,
          f"{_cnt34('container')},{_cnt34('DATABASE')},{_cnt34('file')}")
    check("R34 edge types are canonicalized (case + synonyms)",
          _cet34("DEPENDS_ON") == "depends_on" and _cet34("call") == "calls"
          and _cet34("nope") is None, f"{_cet34('DEPENDS_ON')},{_cet34('call')}")
    from backend.graph_schema import validate_graph as _vg34
    _g34 = {"nodes": [
        {"id": "sys://r", "type": "system", "name": "R", "parent": None, "evidence": ["a"]},
        {"id": "cont://r/a", "type": "container", "name": "A", "parent": "sys://r", "evidence": ["a"]},
    ], "edges": [{"source": "cont://r/a", "target": "sys://r", "type": "DEPENDS_ON"}]}
    _v34 = _vg34(_g34)
    check("R34 validation accepts mis-cased types and canonicalizes in place",
          _v34.get("ok") and _g34["nodes"][0]["type"] == "System"
          and _g34["edges"][0]["type"] == "depends_on", str(_v34)[:160])
    import agent.core as _agent_core34
    _prose = ('Here is the analysis of the system.\n\nThe graph is:\n'
              '{"nodes":[{"id":"sys://x","type":"system","parent":null,"name":"X",'
              '"evidence":["f"]}],"edges":[]}\nThat is all.')
    _pg34 = _agent_core34.parse_graph(_prose)
    check("R34 a graph wrapped in prose is parsed and types canonicalized",
          _pg34["nodes"][0]["type"] == "System" and len(_pg34["nodes"]) == 1, str(_pg34)[:160])

    # R35 - an aspect pass is salvaged (bad edges dropped), not discarded wholesale
    from backend import runner as _runner35
    _ev35: list = []
    _g35 = {"nodes": [
        {"id": "sys://s", "type": "System", "name": "S", "parent": None},
        {"id": "cont://s", "type": "Container", "name": "C", "parent": "sys://s"},
        {"id": "comp://s/x", "type": "Component", "name": "X", "parent": "cont://s"},
        {"id": "comp://s/y", "type": "Component", "name": "Y", "parent": "cont://s"},
    ], "edges": [
        {"source": "comp://s/x", "target": "sys://s", "type": "reads"},      # invalid: reads needs data
        {"source": "comp://s/x", "target": "comp://s/y", "type": "depends_on"},
    ]}
    _out35, _val35 = _runner35._salvage_aspect(_g35, "data", lambda lvl, txt: _ev35.append(txt))
    _kept35 = {n["id"] for n in _out35["nodes"]}
    _pairs35 = {(e["source"], e["target"]) for e in _out35["edges"]}
    check("R35 aspect salvage drops bad edges but keeps nodes",
          _val35["ok"] and _kept35 == {"sys://s", "cont://s", "comp://s/x", "comp://s/y"}
          and ("comp://s/x", "comp://s/y") in _pairs35
          and ("comp://s/x", "sys://s") not in _pairs35, str(_ev35)[:140])

    # R36 - the aspect prompt steers the model toward aspect nodes (not the structure)
    from backend.prompt import build_aspect_prompt as _bap36
    _p36 = _bap36("archide", "interface", {"Interface", "Operation"}, {"exposes"}, {},
                  "{}", relevant_sources=[("a.py", "x = 1")])
    check("R36 the aspect prompt steers to aspect nodes",
          "## What to look for in this aspect" in _p36 and "Look for HTTP" in _p36
          and "You MUST add at least one" in _p36, _p36[:140])

    # R38 - reconciliation is bounded to the gap elements + their ancestors, not the whole graph
    from backend.aspect_pass import reconcile_subgraph as _rsub38
    _nodes38 = [
        {"id": "system://r", "type": "System", "parent": None},
        {"id": "cont://r", "type": "Container", "parent": "system://r"},
        {"id": "comp://r/a", "type": "Component", "parent": "cont://r"},
        {"id": "comp://r/gap", "type": "Component", "parent": "comp://r/a"},
    ] + [{"id": f"comp://r/filler{i}", "type": "Component", "parent": "cont://r"} for i in range(50)]
    _g38 = {"nodes": _nodes38,
            "edges": [{"source": "cont://r", "target": "comp://r/a", "type": "depends_on"}]}
    _sub38 = _rsub38(_g38, {"no_evidence": ["comp://r/gap"], "no_edges": []}, max_nodes=10)
    _ids38 = [n["id"] for n in _sub38["nodes"]]
    check("R38 reconciliation bounds the graph to the gap + its ancestors",
          "comp://r/gap" in _ids38 and "system://r" in _ids38 and "cont://r" in _ids38
          and len(_ids38) <= 10 and not any("filler" in i for i in _ids38), str(_ids38))

    # R39 - near-duplicate nodes are consolidated (noise reduction)
    from backend import consolidate as _cons39
    _g39 = {"nodes": [
        {"id": "op://x/run", "type": "Operation", "name": "run", "parent": "iface://x"},
        {"id": "op://x/run-2", "type": "Operation", "name": "run", "parent": "iface://x"},
        {"id": "op://y/run", "type": "Operation", "name": "run", "parent": "iface://y"},
        {"id": "op://x/stop", "type": "Operation", "name": "stop", "parent": "iface://x"},
        {"id": "op://x/child", "type": "Operation", "name": "child", "parent": "op://x/run-2"},
    ], "edges": [
        {"source": "op://x/run", "target": "op://x/stop", "type": "depends_on"},
        {"source": "op://x/run-2", "target": "op://x/stop", "type": "depends_on"},
    ]}
    _out39, _rep39 = _cons39.dedupe(_g39)
    _ids39 = {n["id"] for n in _out39["nodes"]}
    _pairs39 = {(e["source"], e["target"]) for e in _out39["edges"]}
    _par39 = {n["id"]: n.get("parent") for n in _out39["nodes"]}
    check("R39 duplicate nodes are merged and edges+parents re-pointed",
          _ids39 == {"op://x/run", "op://y/run", "op://x/stop", "op://x/child"} and _rep39["merged"] == 1
          and _pairs39 == {("op://x/run", "op://x/stop")}
          and _par39["op://x/child"] == "op://x/run", f"{_ids39} {_rep39} {_par39}")

    # G2 п.28 - atomic model delivery + sha256 receipt (ADR-0030)
    try:
        from backend import model_store as _ms
        _ms_ok = True
    except Exception as _exc:
        _ms_ok = False
        print("G2 model_store unavailable:", _exc)
    if _ms_ok:
        import hashlib as _hl
        _md = pathlib.Path(tempfile.mkdtemp())
        _ms.save_model({"nodes": [{"id": "a", "type": "System", "name": "A"}], "edges": []}, _md, "model")
        _mf = _md / "model.json"
        _rc = _md / "model.json.sha256"
        _fs = _hl.sha256(_mf.read_bytes()).hexdigest()
        check("G2 a model write leaves a sha256 receipt",
              _rc.is_file() and _rc.read_text().strip() == _fs
              and _ms.read_receipt(_md, "model") == _fs, str(_rc))
        _before = _mf.read_text()
        _orig_replace = os.replace

        def _boom(*_a, **_k):
            raise OSError("disk full")

        os.replace = _boom
        try:
            _raised_b = False
            try:
                _ms.save_model({"nodes": [{"id": "b", "type": "System", "name": "B"}], "edges": []},
                               _md, "model")
            except OSError:
                _raised_b = True
        finally:
            os.replace = _orig_replace
        _leftover = sorted(p.name for p in _md.iterdir()
                           if p.name not in ("model.json", "model.json.sha256"))
        check("G2 a failed write does not corrupt the model",
              _raised_b and _mf.read_text() == _before and not _leftover,
              f"raised={_raised_b} leftover={_leftover}")
        shutil.rmtree(_md, ignore_errors=True)

    # G2 п.29 - machine-readable diagnostics with stable rule codes (ADR-0031)
    try:
        from backend import diagnostics as _diag
        _diag_ok = True
    except Exception as _exc:
        _diag_ok = False
        print("G2 diagnostics unavailable:", _exc)
    if _diag_ok:
        req("POST", "/api/docs", {"user": "g2diag", "name": "d.md", "kind": "md",
                                  "content": "- REQ-99: the system shall be observable\n"})
        req("PUT", "/api/models/g2diag", {"graph": {"nodes": [
            {"id": "sys://g2diag", "type": "System", "name": "G2", "parent": None, "evidence": ["a"]},
        ], "edges": []}})
        st, rv = req("POST", "/api/models/g2diag/review", {"user": "g2diag"})
        _dg = rv.get("diagnostics") or []
        _codes = {d.get("code") for d in _dg}
        check("G2 diagnostics carry stable rule codes",
              st == 200 and _dg and _codes <= _diag.RULE_CODES and "doc_gap" in _codes
              and all({"severity", "subject", "supported_fixes"} <= set(d) for d in _dg),
              str(_dg)[:200])
        st, r_acc = req("POST", "/api/models/acc/acceptance", {"result": delivered})
        check("G2 acceptance diagnostics carry diff codes",
              st == 200
              and "diff_missing_node" in {d.get("code") for d in (r_acc.get("diagnostics") or [])},
              str(r_acc.get("diagnostics"))[:160])
        _fed = _diag.federate(
            review={"issues": [{"kind": "missing_evidence", "node": "n1"}], "proposals": []},
            validation={"errors": ["boom"], "warnings": ["hmm"]},
            diff={"missing": [{"id": "m1", "type": "Component", "in_scope": True}],
                  "extra": [{"id": "e1"}], "requirements": {"uncovered": ["REQ-9"]}})
        _fcodes = {d["code"] for d in _fed}
        check("G2 diagnostics federate review, validation and diff",
              {"missing_evidence", "validation_error", "validation_warning",
               "diff_missing_node", "diff_extra_node", "diff_requirement_uncovered"} <= _fcodes,
              str(sorted(_fcodes)))

    # G2 п.31 - the layout IR keeps authored positions and routes (ADR-0033)
    req("PUT", "/api/models/g2layout", {"graph": {"nodes": [
        {"id": "sys://g2l", "type": "System", "name": "L", "parent": None, "evidence": ["a"]},
    ], "edges": []}})
    st, _ = req("PUT", "/api/models/g2layout/layout", {
        "mode": "manual", "layout": "c4",
        "positions": {"sys://g2l": {"x": 123, "y": 45}},
        "routes": {"sys://g2l|sys://g2l": {"x": 10, "y": 20}}})
    _, _got = req("GET", "/api/models/g2layout/layout")
    check("G2 the layout store keeps authored routes",
          st == 200
          and _got.get("positions", {}).get("sys://g2l") == {"x": 123.0, "y": 45.0}
          and _got.get("routes", {}).get("sys://g2l|sys://g2l") == {"x": 10.0, "y": 20.0},
          str(_got)[:200])
    _st_bad, _ = req("PUT", "/api/models/g2layout/layout",
                     {"mode": "manual", "routes": {"bad": {"x": "no"}}})
    check("G2 malformed routes are rejected", _st_bad == 400, str(_st_bad))

    # restore a sane config
    put_config({"llm": {"mode": "mock"}, "agent": {"runner": "local"}, "context": {"compare_docs": False}})

    failed = [name for name, ok, _ in RESULTS if not ok]
    print(f"\nAPI: {len(RESULTS) - len(failed)}/{len(RESULTS)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
