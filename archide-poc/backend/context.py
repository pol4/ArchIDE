"""Host-side source collection.

Reads a bounded set of text files from a repository so they can be uploaded to
the agent service over the network (no bind mounts required).

Selection follows a Repomix-style precedence (ADR-0025): explicit ``ignore``
patterns beat ignore files (``.archideignore`` / ``.ignore`` / ``.gitignore`` /
``.git/info/exclude``, deeper files win), which beat the built-in default list.
Files that look like they carry a secret are excluded. An optional ``report``
records what was dropped and why (ignored / secret / truncated).

By default documentation is excluded so the architecture graph is reconstructed
from **source code**, not from prose.
"""
from __future__ import annotations

import functools
import re
import shutil
import subprocess
from pathlib import Path

from . import secrets as secrets_mod

# Built-in defaults (adapted from Repomix's defaultIgnore): directories and file
# names that never carry architecture signal and only spend the context budget.
SKIP_DIRS = {
    ".git", ".hg", ".svn", "node_modules", "bower_components", "dist", "build",
    "out", "venv", ".venv", "env", "__pycache__", ".idea", ".vscode", "target",
    "vendor", ".gradle", ".mypy_cache", ".pytest_cache", ".ruff_cache",
    "coverage", ".nyc_output", ".next", ".nuxt", "bin", "obj", "logs", "tmp", "temp",
}
DEFAULT_IGNORE_FILES = {
    ".DS_Store", "Thumbs.db", "package-lock.json", "yarn.lock", "pnpm-lock.yaml",
    "bun.lock", "Cargo.lock", "composer.lock", "Gemfile.lock", "go.sum",
}
DEFAULT_IGNORE_GLOBS = ("*.log", "*.min.js", "*.min.css", "*.map")
_IGNORE_FILES = (".archideignore", ".ignore", ".gitignore")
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


def _glob_to_regex(pattern: str) -> str:
    """gitignore-lite: `**` spans `/`, `*` and `?` stay inside one path segment."""
    rx = ""
    i = 0
    while i < len(pattern):
        if pattern.startswith("**", i):
            rx += ".*"
            i += 2
            if i < len(pattern) and pattern[i] == "/":
                i += 1
            continue
        ch = pattern[i]
        if ch == "*":
            rx += "[^/]*"
        elif ch == "?":
            rx += "[^/]"
        else:
            rx += re.escape(ch)
        i += 1
    return rx


@functools.lru_cache(maxsize=None)
def _pattern_regex(pattern: str) -> re.Pattern:
    pat = pattern.strip()
    anchored = pat.startswith("/") or "/" in pat.rstrip("/")
    pat = pat.lstrip("/").rstrip("/")
    prefix = "" if anchored else r"(?:.*/)?"
    return re.compile(prefix + _glob_to_regex(pat) + r"(?:/.*)?$")


def _match(rel: str, pattern: str) -> bool:
    return bool(_pattern_regex(pattern).match(rel))


def _ignore_rules(repo: Path) -> list[tuple[str, str]]:
    """`(base_dir, pattern)` from ignore files, deepest first (deeper files win)."""
    found: list[tuple[str, Path]] = []
    for name in _IGNORE_FILES:
        for path in repo.rglob(name):
            if ".git" in path.parts:
                continue
            base = "" if path.parent == repo else str(path.parent.relative_to(repo))
            found.append((base, path))
    exclude = repo / ".git" / "info" / "exclude"
    if exclude.is_file():
        found.append(("", exclude))
    rules: list[tuple[str, str]] = []
    for base, path in sorted(found, key=lambda item: item[0].count("/"), reverse=True):
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for line in text.splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                rules.append((base, line))
    return rules


def _ignored_by_files(rel: str, rules: list[tuple[str, str]]) -> str | None:
    for base, pattern in rules:
        sub = rel
        if base:
            if not rel.startswith(base + "/"):
                continue
            sub = rel[len(base) + 1:]
        if _match(sub, pattern):
            return f"ignore:{pattern}"
    return None


def _skipped_dir(rel: str) -> str | None:
    """The nearest built-in-ignored ancestor directory of ``rel`` (or ``None``)."""
    parts = rel.split("/")
    for index, part in enumerate(parts[:-1]):
        if part in SKIP_DIRS:
            return "/".join(parts[:index + 1])
    return None


def _ignored_by_default(rel: str) -> str | None:
    name = rel.rsplit("/", 1)[-1]
    if name in DEFAULT_IGNORE_FILES or name == ".env" or name.startswith(".env."):
        return f"default:{name}"
    for glob in DEFAULT_IGNORE_GLOBS:
        if _match(name, glob):
            return f"default:{glob}"
    return None


def approx_tokens(text: str) -> int:
    """Approximate token count for ``text`` (stdlib-only: ~4 characters per token)."""
    return (len(text) + 3) // 4


def token_count(files) -> int:
    """Total approximate tokens across ``(path, content)`` pairs (G1, ADR-0026)."""
    return sum(approx_tokens(content) for _path, content in files)


def token_tree(files) -> str:
    """A directory tree annotated with per-directory token sums (G1, ADR-0026).

    The "token-count tree" idea from Repomix: it shows where the context budget is
    actually spent (which directories dominate), so the budget is tunable.
    """
    tree: dict = {}
    for path, content in files:
        node = tree
        for part in str(path).split("/"):
            node = node.setdefault(part, {})
        node["__tokens__"] = node.get("__tokens__", 0) + approx_tokens(content)

    def subtotal(node: dict) -> int:
        return sum(value if key == "__tokens__" else subtotal(value)
                   for key, value in node.items())

    lines: list[str] = []

    def walk(node: dict, prefix: str) -> None:
        entries = sorted((n, c) for n, c in node.items() if n != "__tokens__")
        for index, (name, child) in enumerate(entries):
            last = index == len(entries) - 1
            lines.append(f"{prefix}{'└── ' if last else '├── '}{name}  [{subtotal(child)} tok]")
            walk(child, prefix + ("    " if last else "│   "))

    walk(tree, "")
    return "\n".join(lines)


def recent_files(repo: Path, limit: int = 50) -> list[str]:
    """Files changed in the last ``limit`` commits, most recent first (G1, ADR-0027).

    Only a git work-tree root (``repo/.git``) with ``git`` on PATH is considered;
    anything else returns an empty list, so non-git directories are unaffected.
    Local only — no network.
    """
    if not (repo / ".git").exists():
        return []
    git = shutil.which("git")
    if not git:
        return []
    try:
        proc = subprocess.run(
            [git, "-C", str(repo), "log", f"-n{int(limit)}", "--name-only", "--pretty=format:"],
            capture_output=True, text=True, timeout=20,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    if proc.returncode != 0:
        return []
    seen: list[str] = []
    for line in proc.stdout.splitlines():
        rel = line.strip()
        if rel and rel not in seen and (repo / rel).is_file():
            seen.append(rel)
    return seen


def collect_files(repo: Path, include_docs: bool = False, docs_only: bool = False,
                  ignore: list[str] | None = None, report: dict | None = None,
                  recent: list[str] | None = None, trust_ignore: bool = True) -> list[tuple[str, str]]:
    files: list[tuple[str, str]] = []
    total = 0
    rules = _ignore_rules(repo) if trust_ignore else []    # G1/ADR-0029: a remote repo's own ignore files
    custom = [str(p).strip() for p in (ignore or []) if str(p).strip()]

    def drop(rel: str, reason: str) -> None:
        if report is not None:
            report.setdefault("ignored", []).append({"path": rel, "reason": reason})

    def skip_reason(rel: str) -> str | None:
        for pattern in custom:                       # custom patterns win
            if _match(rel, pattern):
                return f"custom:{pattern}"
        by_file = _ignored_by_files(rel, rules)       # then ignore files
        if by_file:
            return by_file
        return _ignored_by_default(rel)               # then built-in defaults

    def read_text(path: Path) -> tuple[str, bool]:
        content = path.read_text(encoding="utf-8", errors="ignore")
        if len(content) > MAX_FILE_BYTES:
            return content[:MAX_FILE_BYTES] + "\n... [truncated]", True
        return content, False

    def add(path: Path, content: str) -> None:
        nonlocal total
        files.append((str(path.relative_to(repo)), content))
        total += len(content)

    def note_truncated(rel: str, truncated: bool) -> None:
        if truncated and report is not None:
            report.setdefault("truncated", []).append(rel)

    candidates: list[Path] = []
    skipped_dirs: set[str] = set()                  # built-in dirs, each reported once
    for path in sorted(repo.rglob("*")):
        if not path.is_file():
            continue
        rel = str(path.relative_to(repo))
        skipped = _skipped_dir(rel)                 # built-in dirs, relative to the repo
        if skipped:
            if skipped not in skipped_dirs:
                skipped_dirs.add(skipped)
                drop(skipped + "/", f"default:{skipped.rsplit('/', 1)[-1]}/")
            continue
        reason = skip_reason(rel)
        if reason:
            drop(rel, reason)
            continue
        is_doc = _is_doc(path)
        if docs_only and not is_doc:
            continue
        if not docs_only and not include_docs and is_doc:
            continue
        if path.suffix.lower() not in TEXT_EXT and path.name.lower() != "dockerfile":
            continue
        candidates.append(path)

    if recent:                                      # G1/ADR-0027: recent files first (survive the caps)
        rank = {rel: index for index, rel in enumerate(recent)}
        candidates.sort(key=lambda p: (rank.get(str(p.relative_to(repo)), len(rank)),
                                       str(p.relative_to(repo))))
        if report is not None:
            report["recent"] = len(rank)

    handled: set[Path] = set()                       # decided: added, secret-dropped or unreadable
    cache: dict[Path, tuple[str, bool]] = {}         # read once, reused by phase 2
    for path in candidates:                         # phase 1: structural manifests first
        try:
            content, truncated = read_text(path)
        except OSError:
            handled.add(path)
            continue
        cache[path] = (content, truncated)
        secret = secrets_mod.find(content)
        if secret:
            drop(str(path.relative_to(repo)), f"secret:{secret}")
            handled.add(path)                       # do not re-report it in phase 2
            continue
        if _is_structural_manifest(path, content):
            add(path, content)
            handled.add(path)
            note_truncated(str(path.relative_to(repo)), truncated)
    for path in candidates:                         # phase 2: the rest, up to the caps
        if path in handled:
            continue
        content, truncated = cache[path]
        add(path, content)
        note_truncated(str(path.relative_to(repo)), truncated)
        if len(files) >= MAX_FILES or total >= MAX_TOTAL_BYTES:
            break

    if report is not None:
        report["files"] = len(files)
        report["bytes"] = total
        report.setdefault("ignored", [])
        report.setdefault("truncated", [])
    return files
