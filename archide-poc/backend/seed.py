"""Deterministic structure seeder (R11/A2).

Builds a C4 skeleton (**System → Container → Component → Module**) from a set of
repository files purely heuristically — no LLM. It gives the reconstruction a
stable, evidence-backed floor that the agent then refines, and it is exposed as
the stateless ACI tool ``POST /api/seed``.

Rules (all deterministic):

* the root is a single ``System`` named after the project prefix;
* a **Container** is a directory that carries a build/package manifest
  (``package.json``, ``pyproject.toml``, ``go.mod``, ``Dockerfile``, …); if no
  manifest is found, a single container holds the sources;
* a **Component** is a first-level package under a container that contains source
  files;
* a **Module** is a source file (bounded by ``max_modules``);
* every element carries ``evidence`` (the file path that justified it), so the
  result already satisfies the metamodel anchor rules.
"""
from __future__ import annotations

import re
from pathlib import Path

MANIFESTS = {
    "package.json", "pyproject.toml", "requirements.txt", "setup.py", "go.mod",
    "pom.xml", "build.gradle", "cargo.toml", "composer.json", "gemfile",
    "dockerfile", "docker-compose.yml", "docker-compose.yaml",
    "pipfile", "poetry.lock",
}
SOURCE_EXT = {
    ".py", ".js", ".ts", ".tsx", ".jsx", ".mjs", ".cjs", ".java", ".go", ".rs",
    ".rb", ".php", ".cs", ".kt", ".swift", ".scala", ".c", ".h", ".cpp", ".hpp",
}
SKIP_DIRS = {
    "node_modules", ".git", "dist", "build", "out", "venv", ".venv",
    "__pycache__", "target", "vendor", ".idea", ".vscode", ".mypy_cache",
    ".pytest_cache", ".next", ".turbo", "coverage", ".cache",
}

_PY_IMPORT = re.compile(r"^\s*(?:from\s+([\w.]+)\s+import|import\s+([\w.]+))", re.M)
_JS_IMPORT = re.compile(r"(?:from\s+|require\(\s*)['\"]([^'\"]+)['\"]")
# R11/A2.3: HTTP routes → Interface/Operation nodes (with an `exposes` edge).
_ROUTE = re.compile(r"(?:@\w+(?:\.\w+)*|(?:app|router|server|api))\.(get|post|put|delete|patch|route)\("
                    r"\s*['\"]([^'\"]+)['\"]", re.I)


def _imports(content: str) -> set[str]:
    """Module specifiers imported by a source file (Python + JS/TS)."""
    specifiers: set[str] = set()
    for a, b in _PY_IMPORT.findall(content or ""):
        if a:
            specifiers.add(a)
        if b:
            specifiers.add(b)
    for spec in _JS_IMPORT.findall(content or ""):
        specifiers.add(spec)
    return specifiers


def _token(spec: str) -> str:
    """The last symbolic segment of an import specifier (``./db`` → ``db``)."""
    raw = spec.split("/")[-1]
    return raw.split(".")[0].lower()


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-") or "app"


# R11/A2.4: Kubernetes manifests → the C4 skeleton. A **Deployment/StatefulSet** is a
# deployable service (→ C4 Container); a **DaemonSet/Job/CronJob** is infrastructure
# (sidecar / batch) and goes to the deployment aspect (→ InfraResource), not C4.
_K8S_SERVICE_KINDS = {"deployment", "statefulset"}
_K8S_INFRA_KINDS = {"daemonset", "job", "cronjob"}
_K8S_WORKLOAD_KINDS = _K8S_SERVICE_KINDS | _K8S_INFRA_KINDS
_KIND_LINE = re.compile(r"^\s*kind:\s*['\"]?([A-Za-z]+)", re.M)
_NAME_LINE = re.compile(r"^\s*name:\s*['\"]?([^\s'\"#]+)", re.M)


def _k8s_workloads(files) -> list[tuple[str, str, str]]:
    """Return ``(kind, workload name, manifest path)`` for Kubernetes workloads.

    Scans **every** document in a multi-doc YAML, pairing each workload ``kind:`` with
    the ``name:`` that follows it (before the next ``kind:``), so a CronJob further down
    the file is not missed.
    """
    out: list[tuple[str, str, str]] = []
    for path, content in files:
        if Path(path).suffix.lower() not in (".yaml", ".yml"):
            continue
        text = content or ""
        for kind in _KIND_LINE.finditer(text):
            if kind.group(1).lower() not in _K8S_WORKLOAD_KINDS:
                continue
            nxt = _KIND_LINE.search(text, kind.end())
            name = _NAME_LINE.search(text, kind.end())
            if not name or (nxt and name.start() >= nxt.start()):
                continue
            if "{" in name.group(1) or "$" in name.group(1):
                continue
            out.append((kind.group(1).lower(), name.group(1), path))
    return out


# R11/A2.4: a Gateway/HTTPRoute `backendRefs` entry names a Service (a deployable unit
# that may have no workload manifest in the repo, e.g. admin-ui) — collect them so the
# C4 skeleton includes route-facing services too.
_BACKEND_REFS_INLINE = re.compile(r"backendRefs:\s*\[([^\]]*)\]")
_BACKEND_REFS_BLOCK = re.compile(r"backendRefs:\s*\n((?:[ \t]+-[^\n]*\n?)+)")
_KIND_GATEWAY = re.compile(r"^\s*kind:\s*['\"]?(HTTPRoute|Gateway)\b", re.M)
_REF_NAME = re.compile(r"name:\s*['\"]?([\w.-]+)")


def _k8s_backend_refs(files) -> list[tuple[str, str]]:
    """Return ``(service name, manifest path)`` for Gateway/HTTPRoute backendRefs."""
    out: list[tuple[str, str]] = []
    for path, content in files:
        if Path(path).suffix.lower() not in (".yaml", ".yml"):
            continue
        text = content or ""
        if not _KIND_GATEWAY.search(text):
            continue
        for m in _BACKEND_REFS_INLINE.finditer(text):
            for name in _REF_NAME.finditer(m.group(1)):
                out.append((name.group(1), path))
        for m in _BACKEND_REFS_BLOCK.finditer(text):
            for name in _REF_NAME.finditer(m.group(1)):
                out.append((name.group(1), path))
    return out


def _is_source(path: str) -> bool:
    return Path(path).suffix.lower() in SOURCE_EXT


# R11/A2.5: inter-service relationships. The reconstruction used to derive `depends_on`
# from code imports (module-internal), which put *fabricated* links in the C4. The real
# service-to-service calls live in the deployment: Kubernetes service URLs in a
# workload's `env` (`http://<svc>.<ns>.svc...`). Parse them into C4 edges.
_SVC_URL_RE = re.compile(r"https?://([a-z0-9][a-z0-9-]*)\.[a-z0-9][a-z0-9-]*\.svc", re.I)
_APP_LABEL = re.compile(r"^[ \t]+app:\s*['\"]?([\w.-]+)", re.M)
_WORKLOAD_KIND_DOC = re.compile(r"^\s*kind:\s*['\"]?(Deployment|StatefulSet|DaemonSet)\b", re.M)

# R11/A2.5: the repository keeps an authoritative network-flow matrix (`deploy/
# netmatrix.yaml`, generated from the live NetworkPolicies): literal
# `{from_ns[from_pod], to_ns[to_pod], port}` rows. It is the real source of the C4
# service-to-service relationships (the code-import `depends_on` was fabricated).
_NET_FROM_POD = re.compile(r'from_pod:\s*\{[^}]*"app"\s*:\s*"([\w.-]+)"')
_NET_TO_POD = re.compile(r'to_pod:\s*\{[^}]*"app"\s*:\s*"([\w.-]+)"')
_NET_FROM_NS = re.compile(r"from_ns:\s*([\w.-]+)")
_NET_TO_NS = re.compile(r"to_ns:\s*([\w.-]+)")


def _netmatrix_flows(files) -> list[tuple[str, str, str]]:
    """Return ``(from service, to service, path)`` from the network-flow matrix.

    Only rows that pin BOTH endpoints to a pod (``from_pod``/``to_pod`` app label) yield a
    precise service→service edge; namespace-only rows are skipped (a namespace holds many
    services, so a ns→service edge would be ambiguous).
    """
    out: list[tuple[str, str, str]] = []
    for path, content in files:
        if "netmatrix" not in Path(path).name:
            continue
        for line in (content or "").splitlines():
            line = line.strip()
            if not line.startswith("- {"):
                continue
            frm = _NET_FROM_POD.search(line)
            to = _NET_TO_POD.search(line)
            if frm and to and frm.group(1).lower() != to.group(1).lower():
                out.append((frm.group(1), to.group(1), path))
    return out


def _service_deps(files) -> list[tuple[str, str, str]]:
    """Deployment env service URLs (fallback), parsed per workload document."""
    out: list[tuple[str, str, str]] = []
    for path, content in files:
        if Path(path).suffix.lower() not in (".yaml", ".yml"):
            continue
        for doc in re.split(r"(?m)^---[ \t]*$", content or ""):
            if not _WORKLOAD_KIND_DOC.search(doc):
                continue
            app = _APP_LABEL.search(doc)
            if not app:
                continue
            frm = app.group(1)
            seen: set[str] = set()
            for svc in _SVC_URL_RE.findall(doc):
                if svc.lower() != frm.lower() and svc.lower() not in seen:
                    seen.add(svc.lower())
                    out.append((frm, svc, path))
    return out


def _skipped(path: str) -> bool:
    return any(part in SKIP_DIRS for part in Path(path).parts)


def _first(paths, root: str) -> str:
    """The first path that sits under ``root`` (for a container's evidence)."""
    for path in paths:
        parent = str(Path(path).parent)
        if root in ("", "."):
            return path
        if parent == root or parent.startswith(root + "/"):
            return path
    return paths[0] if paths else ""


def seed_structure(files, prefix: str = "app", max_modules: int = 300) -> dict:
    """Return a deterministic ``{nodes, edges}`` C4 skeleton for ``files``."""
    files = [(str(p), str(c or "")) for p, c in files]
    sources = [(p, c) for p, c in files if not _skipped(p) and _is_source(p)]
    manifests = [(p, c) for p, c in files if Path(p).name.lower() in MANIFESTS]

    root_id = f"sys://{_slug(prefix)}"
    nodes = [{"id": root_id, "type": "System", "name": prefix, "parent": None, "evidence": []}]
    edges: list[dict] = []
    if not sources and not manifests:
        return {"nodes": nodes, "edges": edges}

    # container roots: directories carrying a manifest; otherwise a single root
    roots = sorted({str(Path(p).parent) for p, _ in manifests})
    if not roots:
        roots = [""]

    # root_of is O(roots); cache it per path and bucket the sources once so the
    # container loop is not O(sources·roots²) on a monorepo with many manifests.
    root_cache: dict[str, str] = {}

    def root_of(path: str) -> str:
        cached = root_cache.get(path)
        if cached is not None:
            return cached
        parent = str(Path(path).parent)
        best = ""
        for root in roots:
            if root in ("", "."):
                candidate = ""
            else:
                candidate = root if parent == root or parent.startswith(root + "/") else None
            if candidate is None:
                continue
            if len(candidate) > len(best):
                best = candidate
        root_cache[path] = best
        return best

    by_root: dict[str, list] = {}
    for p, c in sources:
        by_root.setdefault(root_of(p), []).append((p, c))

    containers: list[tuple[str, str]] = []
    for root in roots:
        under = by_root.get(root, [])
        evidence = [p for p, _ in manifests if str(Path(p).parent) == (root or ".")]
        name = Path(root).name if root not in ("", ".") else prefix
        cid = f"container://{_slug(prefix)}/{_slug(name)}"
        if not evidence:
            first = _first([p for p, _ in under], root)
            if first:
                evidence = [first]
        nodes.append({"id": cid, "type": "Container", "name": name or prefix,
                      "parent": root_id, "evidence": evidence[:3]})
        containers.append((root, cid))

    def container_for(path: str) -> str:
        root = root_of(path)
        for r, cid in containers:
            if r == root:
                return cid
        return containers[0][1]

    # R11/A2.4: from Kubernetes manifests — services → C4 Containers, sidecars/batch
    # (DaemonSet/Job/CronJob) → deployment-aspect InfraResource nodes. Deduped by name
    # against the directory containers so a K8s-centric repo's structure matches reality.
    _have = {str(c["name"]).lower() for c in nodes if c["type"] in ("Container", "InfraResource")}
    _pfx = _slug(prefix)
    for _kind, _wname, _wpath in _k8s_workloads(files):
        _slugname = _slug(_wname)
        if not _slugname or _wname.lower() in _have:
            continue
        _have.add(_wname.lower())
        _type = "Container" if _kind in _K8S_SERVICE_KINDS else "InfraResource"
        _scheme = "container" if _type == "Container" else "infraresource"
        nodes.append({"id": f"{_scheme}://{_pfx}/{_slugname}", "type": _type,
                      "name": _wname, "parent": root_id, "evidence": [_wpath]})
    for _bname, _bpath in _k8s_backend_refs(files):     # route-facing services
        _bslug = _slug(_bname)
        if not _bslug or _bname.lower() in _have:
            continue
        _have.add(_bname.lower())
        nodes.append({"id": f"container://{_pfx}/{_bslug}", "type": "Container",
                      "name": _bname, "parent": root_id, "evidence": [_bpath]})

    # R11/A2.5: real service→service edges from K8s service URLs in the deployment env
    # (the C4 relationships). Referenced services are materialised as Containers so the
    # edge is valid; the edges themselves are preserved by _merge_seed_floor.
    _by_name: dict[str, str] = {}
    for _n in nodes:
        if _n["type"] in ("Container", "InfraResource"):
            _by_name.setdefault(str(_n["name"]).lower(), _n["id"])

    def _ensure_container(name: str, path: str) -> str:
        key = str(name).lower()
        if key in _by_name:
            return _by_name[key]
        cid = f"container://{_pfx}/{_slug(name)}"
        nodes.append({"id": cid, "type": "Container", "name": name, "parent": root_id, "evidence": [path]})
        _by_name[key] = cid
        return cid

    _deps_seen: set[tuple[str, str]] = set()
    for _frm, _to, _dpath in _netmatrix_flows(files) + _service_deps(files):
        _a = _ensure_container(_frm, _dpath)
        _b = _ensure_container(_to, _dpath)
        if _a != _b and (_a, _b) not in _deps_seen:
            _deps_seen.add((_a, _b))
            edges.append({"source": _a, "target": _b, "type": "depends_on"})

    modules = 0
    seen_components: dict[str, str] = {}
    owner_of: dict[str, str] = {}   # source path -> owning Module (or Component) id
    comp_of: dict[str, str] = {}    # source path -> owning Component id
    for path, _ in sources:
        parent = str(Path(path).parent)
        rel = parent[len(root_of(path)):].strip("/") if root_of(path) not in ("", ".") else parent
        comp_name = rel.split("/")[0] if rel and rel not in (".", "") else "core"
        cid = container_for(path)
        ckey = f"{cid}|{comp_name}"
        if ckey not in seen_components:
            comp_id = f"component://{_slug(prefix)}/{_slug(Path(cid).name)}.{_slug(comp_name)}"
            seen_components[ckey] = comp_id
            nodes.append({"id": comp_id, "type": "Component", "name": comp_name,
                          "parent": cid, "evidence": [path]})
        comp_id = seen_components[ckey]
        comp_of[path] = comp_id
        owner = comp_id
        if modules < max_modules:
            mod_id = f"module://{_slug(prefix)}/{_slug(path)}"
            nodes.append({"id": mod_id, "type": "Module", "name": Path(path).name,
                          "parent": comp_id, "evidence": [path]})
            modules += 1
            owner = mod_id
        owner_of[path] = owner

    # A2.2: derive `depends_on` edges from imports (deterministic, bounded)
    stem_index: dict[str, str] = {}
    for node in nodes:
        if node["type"] == "Module":
            stem_index.setdefault(Path(str(node["name"])).stem.lower(), node["id"])
    comp_index = {str(n["name"]).lower(): n["id"] for n in nodes if n["type"] == "Component"}
    seen_edges: set[tuple[str, str]] = set()
    for path, content in sources:
        owner = owner_of.get(path)
        if not owner:
            continue
        for spec in _imports(content):
            token = _token(spec)
            target = stem_index.get(token) or comp_index.get(token)
            if not target or target == owner or (owner, target) in seen_edges:
                continue
            seen_edges.add((owner, target))
            edges.append({"source": owner, "target": target, "type": "depends_on",
                          "evidence": [path]})

    # A2.3: derive interfaces/operations from HTTP routes (deterministic)
    for path, content in sources:
        comp = comp_of.get(path)
        if not comp:
            continue
        ops = []
        for m in _ROUTE.finditer(content or ""):
            method = m.group(1).upper()
            if method == "ROUTE":
                method = "GET"
            ops.append((method, m.group(2)))
        if not ops:
            continue
        iface_id = f"iface://{_slug(prefix)}/{_slug(path)}"
        nodes.append({"id": iface_id, "type": "Interface", "name": f"{Path(path).name} API",
                      "parent": comp, "evidence": [path]})
        edges.append({"source": comp, "target": iface_id, "type": "exposes", "evidence": [path]})
        for i, (method, route) in enumerate(ops[:20]):
            nodes.append({"id": f"operation://{_slug(prefix)}/{_slug(path)}/{i}", "type": "Operation",
                          "name": f"{method} {route}", "parent": iface_id, "evidence": [path]})

    return {"nodes": nodes, "edges": edges}
