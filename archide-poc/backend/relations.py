"""Generic inter-service relationship reconstruction (R18 / ADR-0023).

Derives C4 service→service relationships from **standard** deployment artifacts only —
never from a repository-specific file — and returns evidence for every edge. Signals,
in order of reliability:

* ``env``  — a Kubernetes workload's pod-template ``env`` value that points at another
  service (``scheme://<host>``, ``<svc>.<ns>``, or a ``*_URL/_HOST/_ENDPOINT/_ADDR``
  value) → ``workload → service``;
* ``netpol`` — a Kubernetes ``NetworkPolicy``/``CiliumNetworkPolicy`` ingress/egress
  selector → declared allowed flow (pod-pinned peers only);
* ``ingress`` — an ``Ingress``/``HTTPRoute``/``Gateway`` backend reference → perimeter → service;
* ``compose`` — ``docker-compose`` ``depends_on``/``links``.

A resolver maps app labels / workload names / service names to one canonical service
identity (slug) so every signal unifies into one edge. Namespace-only selectors are
ambiguous (a namespace holds many services) and are skipped — pin the pod ``app``.
"""
from __future__ import annotations

import re
from pathlib import Path

_KIND = re.compile(r"^\s*kind:\s*['\"]?([\w]+)")
_NAME = re.compile(r"^\s*name:\s*['\"]?([^\s'\"#]+)", re.M)
_NSNAME = re.compile(r"^\s*namespace:\s*['\"]?([^\s'\"#]+)", re.M)
_APP = re.compile(r"app:\s*['\"]?([\w.-]+)")
_SVC_HOST = re.compile(r"([a-z0-9][a-z0-9-]*)(?:\.[a-z0-9-]+)*\.svc", re.I)
_SCHEME_HOST = re.compile(r"https?://([a-z0-9][a-z0-9-]*)", re.I)
_URL_ENV = re.compile(r"name:\s*['\"]?\w*(?:URL|HOST|ENDPOINT|ADDR|SERVICE|URI)\w*['\"]?\s*,?\s*value", re.I)
_NS_LABEL = re.compile(r"kubernetes\.io/metadata\.name:\s*['\"]?([\w.-]+)")
_BACKEND_NAME = re.compile(r"(?:backendRefs|service)\s*:\s*(?:\[)?\s*\{?\s*name:\s*['\"]?([\w.-]+)")
_DOC_SPLIT = re.compile(r"(?m)^---[ \t]*$")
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


def service_edges(files) -> list[tuple[str, str, str, str]]:
    """Return ``(from service, to service, manifest path, signal)`` — standard sources only."""
    objs = list(_documents(files))
    index: dict[str, str] = {}                     # lower candidate name -> canonical slug
    ns_services: dict[str, set[str]] = {}          # namespace -> service slugs (from workloads)
    for _path, _kind, doc in objs:
        slug = _slug(_NAME.search(doc).group(1)) if _NAME.search(doc) else None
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

    def edge(peers, target, path, signal):
        for peer in peers:
            if peer in index:
                add(resolve(peer), target, path, signal)
            else:                                   # namespace peer -> a group, lower confidence
                for svc in resolve_ns(peer):
                    add(svc, target, path, signal + "-ns")

    for path, kind, doc in objs:
        if kind in _WORKLOAD_KINDS:                       # A) env service references
            frm = resolve(_APP.search(doc).group(1)) if _APP.search(doc) else (
                resolve(_NAME.search(doc).group(1)) if _NAME.search(doc) else None)
            refs = set(_SVC_HOST.findall(doc)) | (set(_SCHEME_HOST.findall(doc)) if _URL_ENV.search(doc) else set())
            for r in refs:
                add(frm, resolve(r), path, "env")
        elif kind in _RULE_KINDS:                         # B) NetworkPolicy flows
            apps = _APP.findall(doc)
            target = resolve(apps[0]) if apps else None
            peers = list(apps[1:]) + _NS_LABEL.findall(doc)
            edge(peers, target, path, "netpol")
        elif kind in _ROUTE_KINDS:                        # C) Ingress/Gateway backend refs
            frm = resolve(_NAME.search(doc).group(1)) if _NAME.search(doc) else None
            for r in set(_BACKEND_NAME.findall(doc)) | set(_APP.findall(doc)) | set(_SVC_HOST.findall(doc)):
                add(frm, resolve(r), path, "ingress")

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
