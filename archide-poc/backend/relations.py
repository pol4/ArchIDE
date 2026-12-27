"""Generic inter-service relationship reconstruction (R18 / ADR-0023).

Derives C4 service→service relationships from **standard** deployment artifacts and
source code only — never from a repository-specific file — and returns evidence for every
edge. Helm chart templates are rendered with their ``values.yaml`` first, so literals
hidden behind ``{{ .Values.* }}`` are still visible. Signals, in order of reliability:

* ``env``  — a Kubernetes workload's pod-template ``env`` value that points at another
  service (``scheme://<host>``, ``<svc>.<ns>``, or a ``*_URL/_HOST/_ENDPOINT/_ADDR``
  value) → ``workload → service``;
* ``netpol`` / ``netpol-ns`` — a Kubernetes ``NetworkPolicy``/``CiliumNetworkPolicy``
  ingress/egress rule → declared allowed flow, in the rule's direction (``ingress``:
  peer → target, ``egress``: target → peer); pod-pinned peers are exact, namespace peers
  resolve through a namespace→service map and are marked ``-ns``;
* ``ingress`` — an ``Ingress``/``HTTPRoute``/``Gateway`` backend reference → perimeter → service;
* ``http`` / ``http-env`` — an in-code HTTP client / ``*_URL`` reference corroborating the
  flow (owner = the service named in the file path);
* ``compose`` — ``docker-compose`` ``depends_on``/``links``.

A resolver maps app labels / workload names / service names to one canonical service
identity (slug) so every signal unifies into one edge. A policy's own object name is never
a service — only its pod ``app`` labels are.
"""
from __future__ import annotations

import re
from pathlib import Path

_KIND = re.compile(r"^\s*kind:\s*['\"]?([\w]+)", re.M)
_NAME = re.compile(r"^\s*name:\s*['\"]?([^\s'\"#]+)", re.M)
_NSNAME = re.compile(r"^\s*namespace:\s*['\"]?([^\s'\"#]+)", re.M)
_APP = re.compile(r"app:\s*['\"]?([\w.-]+)")
_SVC_HOST = re.compile(r"([a-z0-9][a-z0-9-]*)(?:\.[a-z0-9-]+)*\.svc", re.I)
_SCHEME_HOST = re.compile(r"https?://([a-z0-9][a-z0-9-]*)", re.I)
_URL_ENV = re.compile(r"name:\s*['\"]?\w*(?:URL|HOST|ENDPOINT|ADDR|SERVICE|URI)\w*['\"]?\s*,?\s*value", re.I)
_NS_LABEL = re.compile(r"(?:kubernetes\.io/metadata\.name|(?:k8s:)?io\.kubernetes\.pod\.namespace)"
                       r":\s*['\"]?([\w.-]+)")
_BACKEND_NAME = re.compile(r"(?:backendRefs|service)\s*:\s*(?:\[)?\s*\{?\s*name:\s*['\"]?([\w.-]+)")
_DOC_SPLIT = re.compile(r"(?m)^---[ \t]*$")
_TMPL = re.compile(r"\{\{-?(.*?)-?\}\}", re.S)
_CODE_EXT = {".py", ".js", ".ts", ".tsx", ".jsx", ".mjs", ".cjs", ".java", ".go", ".rs",
             ".rb", ".php", ".cs", ".kt", ".scala"}
_ENV_REF = re.compile(r"\b([A-Z][A-Z0-9_]*?)_(?:URL|HOST|ENDPOINT|ADDR|SERVICE|URI|BASE)\b")
_WORKLOAD_KINDS = {"Deployment", "StatefulSet", "DaemonSet", "Job", "CronJob"}
_RULE_KINDS = {"NetworkPolicy", "CiliumNetworkPolicy"}
_ROUTE_KINDS = {"Ingress", "HTTPRoute", "Gateway"}


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")


def _documents(files):
    """Yield ``(path, kind, text)`` for every Kubernetes/YAML document that has a kind."""
    for path, content in files:
        if Path(str(path)).suffix.lower() not in (".yaml", ".yml"):
            continue
        for doc in _DOC_SPLIT.split(content or ""):
            m = _KIND.search(doc)
            if m:
                yield str(path), m.group(1), doc


def _names(doc) -> list[str]:
    """Every ``name:`` token in a document (top-level + app label), as candidate identities."""
    out: list[str] = []
    m = _NAME.search(doc)
    if m:
        out.append(m.group(1))
    for a in _APP.findall(doc):
        out.append(a)
    return out


def _flat_values(text: str) -> dict[str, str]:
    """Minimal YAML subset → ``{dotted.path: scalar}`` for nested maps of scalars."""
    out: dict[str, str] = {}
    stack: list[tuple[int, str]] = []
    for raw in (text or "").splitlines():
        line = re.sub(r"(?:^|\s)#.*$", "", raw).rstrip()
        if not line.strip():
            continue
        stripped = line.strip()
        is_item = stripped.startswith("- ")
        indent = len(line) - len(line.lstrip()) + (2 if is_item else 0)
        body = stripped[2:].strip() if is_item else stripped
        m = re.match(r"([A-Za-z0-9_.\-]+):\s*(.*)$", body)
        if not m:
            continue
        key, val = m.group(1), m.group(2).strip().strip("'\"")
        while stack and stack[-1][0] >= indent:
            stack.pop()
        path = ".".join([k for _i, k in stack] + [key])
        if val:
            out[path] = val
        else:
            stack.append((indent, key))
    return out


def _render_template(text: str, values: dict[str, str], chart: str) -> str:
    """Substitute the common Helm expressions (``.Values``/``.Release``/``.Chart`` + ``default``)."""
    def sub(m):
        expr = m.group(1).strip()
        dm = re.search(r'default\s+["\']([^"\']*)["\']', expr)
        fallback = dm.group(1) if dm else m.group(0)
        vm = re.search(r"\.Values\.([A-Za-z0-9_.\-]+)", expr)
        if vm:
            return values.get(vm.group(1), fallback)
        rm = re.search(r"\.Release\.(\w+)", expr)
        if rm:
            return {"Name": chart, "Namespace": "default", "Service": chart}.get(rm.group(1), fallback)
        cm = re.search(r"\.Chart\.(\w+)", expr)
        if cm:
            return {"Name": chart}.get(cm.group(1), fallback)
        return fallback
    return _TMPL.sub(sub, text)


def _render_helm(files):
    """Best-effort render of Helm chart templates with their ``values.yaml`` (R18.1).

    Only files under a chart that ships a ``Chart.yaml`` are rendered; everything else is
    passed through untouched, so non-Helm repositories and un-rendered placeholders are
    unaffected. This un-hides literals hidden behind ``{{ .Values.* }}`` on templated repos.
    """
    chart_dirs = {str(p).rsplit("/", 1)[0] if "/" in str(p) else ""
                  for p, _ in files if Path(str(p)).name in ("Chart.yaml", "Chart.yml")}
    if not chart_dirs:
        return list(files)
    values: dict[str, dict[str, str]] = {}
    names: dict[str, str] = {}
    for p, content in files:
        d = str(p).rsplit("/", 1)[0] if "/" in str(p) else ""
        if d not in chart_dirs:
            continue
        base = Path(str(p)).name
        if base in ("values.yaml", "values.yml"):
            values[d] = _flat_values(content)
        elif base in ("Chart.yaml", "Chart.yml"):
            m = _NAME.search(content or "")
            names[d] = m.group(1) if m else d
    out = []
    for p, content in files:
        ps = str(p)
        chart = next((c for c in chart_dirs
                      if ps.startswith(((c + "/") if c else "") + "templates/")), None)
        if chart is not None:
            content = _render_template(content, values.get(chart, {}), names.get(chart, chart))
        out.append((p, content))
    return out


def _owner_service(path: str, sindex: dict[str, str]) -> str | None:
    """The service named by the path segment closest to the file (deepest match wins)."""
    parts = [s for s in str(path).split("/") if s]
    for seg in reversed(parts[:-1]):               # nearest directory first; skip the file name
        slug = _slug(seg)
        if slug in sindex:
            return sindex[slug]
    return None


def service_edges(files) -> list[tuple[str, str, str, str]]:
    """Return ``(from service, to service, manifest path, signal)`` — standard sources only."""
    files = _render_helm(files)
    objs = list(_documents(files))
    index: dict[str, str] = {}                     # lower candidate name -> canonical slug
    ns_services: dict[str, set[str]] = {}          # namespace -> service slugs (from workloads)
    for _path, _kind, doc in objs:
        slug = _slug(_NAME.search(doc).group(1)) if _NAME.search(doc) else None
        if _kind in _RULE_KINDS:
            # a policy's own name is not a service — only its app labels identify services
            for nm in _APP.findall(doc):
                index.setdefault(nm.lower(), _slug(nm))
        else:
            for nm in _names(doc):
                index.setdefault(nm.lower(), slug or _slug(nm))
        ns = _NSNAME.search(doc)
        wslug = _slug(_APP.search(doc).group(1)) if _APP.search(doc) else slug
        if ns and wslug and _kind in _WORKLOAD_KINDS:
            ns_services.setdefault(ns.group(1), set()).add(wslug)

    def resolve(name):
        return index.get(str(name).lower()) if name else None

    def resolve_ns(ns):
        return set(ns_services.get(str(ns), set()))

    out: list[tuple[str, str, str, str]] = []
    seen: set[tuple[str, str]] = set()

    def add(frm, to, path, signal):
        if frm and to and frm != to and (frm, to) not in seen:
            seen.add((frm, to))
            out.append((frm, to, path, signal))

    for path, kind, doc in objs:
        if kind in _WORKLOAD_KINDS:                       # A) env service references
            frm = resolve(_APP.search(doc).group(1)) if _APP.search(doc) else (
                resolve(_NAME.search(doc).group(1)) if _NAME.search(doc) else None)
            refs = set(_SVC_HOST.findall(doc)) | (set(_SCHEME_HOST.findall(doc)) if _URL_ENV.search(doc) else set())
            for r in refs:
                add(frm, resolve(r), path, "env")
        elif kind in _RULE_KINDS:                         # B) NetworkPolicy flows
            apps = list(_APP.finditer(doc))
            target = resolve(apps[0].group(1)) if apps else None
            egress_at, ingress_at = doc.find("egress:"), doc.find("ingress:")

            def _egress(pos):
                last = None
                for at in (ingress_at, egress_at):
                    if at != -1 and at < pos and (last is None or at > last):
                        last = at
                return egress_at != -1 and last == egress_at

            for m in apps[1:]:
                if _egress(m.start()):
                    add(target, resolve(m.group(1)), path, "netpol")
                else:
                    add(resolve(m.group(1)), target, path, "netpol")
            for m in _NS_LABEL.finditer(doc):
                for svc in resolve_ns(m.group(1)):
                    if _egress(m.start()):
                        add(target, svc, path, "netpol-ns")
                    else:
                        add(svc, target, path, "netpol-ns")
        elif kind in _ROUTE_KINDS:                        # C) Ingress/Gateway backend refs
            frm = resolve(_NAME.search(doc).group(1)) if _NAME.search(doc) else None
            for r in set(_BACKEND_NAME.findall(doc)) | set(_APP.findall(doc)) | set(_SVC_HOST.findall(doc)):
                add(frm, resolve(r), path, "ingress")

    sindex = {_slug(nm): slug for nm, slug in index.items() if slug}
    for path, content in files:                           # E) HTTP clients / env refs in code
        p = str(path)
        if Path(p).suffix.lower() not in _CODE_EXT:
            continue
        owner = _owner_service(p, sindex)
        if not owner:
            continue
        text = content or ""
        for host in set(_SVC_HOST.findall(text)) | set(_SCHEME_HOST.findall(text)):
            add(owner, resolve(host), p, "http")
        for ref in set(_ENV_REF.findall(text)):
            add(owner, resolve(_slug(ref)), p, "http-env")

    for path, content in files:                           # D) docker-compose deps
        if "compose" not in Path(str(path)).name.lower():
            continue
        svc = None
        for line in (content or "").splitlines():
            m = re.match(r"^  ([A-Za-z0-9_.-]+):\s*$", line)
            if m:
                svc = _slug(m.group(1))
                continue
            d = re.match(r"^\s+-\s*([A-Za-z0-9_.-]+)\s*$", line)
            if svc and d:
                add(svc, _slug(d.group(1)), path, "compose")
    return out
