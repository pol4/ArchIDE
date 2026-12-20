"""Host-side source collection.

Reads a bounded set of text files from a repository so they can be uploaded to
the agent service over the network (no bind mounts required).

By default documentation is excluded so the architecture graph is reconstructed
from **source code**, not from prose.
"""
from __future__ import annotations

import re
from pathlib import Path

SKIP_DIRS = {
    ".git", "node_modules", "dist", "build", "venv", ".venv", "__pycache__",
    ".idea", ".vscode", "target", "vendor", ".mypy_cache", ".pytest_cache",
    "coverage", ".next", ".nuxt", "bin", "obj",
}
DOC_SEGMENTS = {"docs", "doc", "documentation"}
DOC_EXTS = {".md", ".rst", ".adoc"}
TEXT_EXT = {
    ".py", ".js", ".ts", ".tsx", ".jsx", ".java", ".go", ".rs", ".rb", ".php",
    ".cs", ".c", ".h", ".cpp", ".hpp", ".kt", ".swift", ".scala", ".sql",
    ".md", ".yaml", ".yml", ".json", ".toml", ".proto", ".sh", ".dockerfile",
}
MAX_FILES = 1000
MAX_FILE_BYTES = 200000
MAX_TOTAL_BYTES = 4_000_000


def _is_doc(path: Path) -> bool:
    return path.suffix.lower() in DOC_EXTS or any(seg in DOC_SEGMENTS for seg in path.parts)


# R11/A2.4: files that pin down deployable structure — build manifests and Kubernetes
# workloads. Collected first (un-capped) so a big repo's services are never dropped by
# the byte/file budget that trims the tail of the alphabetical source list.
_STRUCTURAL_MANIFEST_NAMES = {
    "dockerfile", "package.json", "pyproject.toml", "requirements.txt", "setup.py",
    "go.mod", "cargo.toml", "pom.xml", "build.gradle", "chart.yaml", "docker-compose.yml",
}
_K8S_WORKLOAD_KIND = re.compile(
    r"^\s*kind:\s*['\"]?(Deployment|StatefulSet|DaemonSet|Job|CronJob)\b", re.M)
_K8S_FLOW_KIND = re.compile(
    r"^\s*kind:\s*['\"]?(NetworkPolicy|CiliumNetworkPolicy|Ingress|HTTPRoute|Gateway)\b", re.M)


def _is_structural_manifest(path: Path, content: str) -> bool:
    if path.name.lower() in _STRUCTURAL_MANIFEST_NAMES:
        return True
    if path.suffix.lower() not in (".yaml", ".yml"):
        return False
    return bool(_K8S_WORKLOAD_KIND.search(content or "") or _K8S_FLOW_KIND.search(content or ""))


def collect_files(repo: Path, include_docs: bool = False, docs_only: bool = False) -> list[tuple[str, str]]:
    files: list[tuple[str, str]] = []
    total = 0

    def read_text(path: Path) -> str:
        content = path.read_text(encoding="utf-8", errors="ignore")
        return content[:MAX_FILE_BYTES] + "\n... [truncated]" if len(content) > MAX_FILE_BYTES else content

    def add(path: Path, content: str) -> None:
        nonlocal total
        files.append((str(path.relative_to(repo)), content))
        total += len(content)

    candidates: list[Path] = []
    for path in sorted(repo.rglob("*")):
        if not path.is_file() or any(part in SKIP_DIRS for part in path.parts):
            continue
        is_doc = _is_doc(path)
        if docs_only and not is_doc:
            continue
        if not docs_only and not include_docs and is_doc:
            continue
        if path.suffix.lower() not in TEXT_EXT and path.name.lower() != "dockerfile":
            continue
        candidates.append(path)

    chosen: set[Path] = set()
    for path in candidates:                         # phase 1: structural manifests first
        try:
            content = read_text(path)
        except OSError:
            continue
        if _is_structural_manifest(path, content):
            add(path, content)
            chosen.add(path)
    for path in candidates:                         # phase 2: everything else, up to the caps
        if path in chosen:
            continue
        try:
            add(path, read_text(path))
        except OSError:
            continue
        if len(files) >= MAX_FILES or total >= MAX_TOTAL_BYTES:
            break
    return files
