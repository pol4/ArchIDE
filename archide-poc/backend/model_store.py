"""Model store: canonical serialization and persistence of ArchIDE graphs.

Canonical form is deterministic (sorted nodes/edges, sorted keys) so the same
model always yields the same hash — the basis for versioning (ROADMAP Ф2).
"""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import re
import tempfile

from .constraints import normalize as normalize_constraints


def normalize(model: dict) -> dict:
    nodes = []
    for node in model.get("nodes", []) or []:
        if isinstance(node, dict) and node.get("id"):
            nodes.append(dict(node))
    nodes.sort(key=lambda n: str(n["id"]))

    edges = []
    for edge in model.get("edges", []) or []:
        if isinstance(edge, dict):
            edges.append(dict(edge))
    edges.sort(key=lambda e: (str(e.get("type", "")), str(e.get("source", "")), str(e.get("target", ""))))

    out = {"nodes": nodes, "edges": edges}
    constraints = model.get("constraints")
    if constraints:
        out["constraints"] = normalize_constraints(constraints)
    return out


def canonical(model: dict) -> str:
    return json.dumps(normalize(model), sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def model_hash(model: dict) -> str:
    return hashlib.sha256(canonical(model).encode("utf-8")).hexdigest()[:16]


def _safe_name(name: str) -> str:
    return re.sub(r"[^a-zA-Z0-9._-]+", "-", str(name or "model")).strip("-") or "model"


def atomic_write(path, text: str, encoding: str = "utf-8") -> str:
    """Write ``text`` to ``path`` atomically (temp file + fsync + ``os.replace``, G2/ADR-0030).

    A failure never corrupts an existing file: the previous content is untouched and
    the temporary file is removed. Returns the sha256 of the written bytes.
    """
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = text.encode(encoding)
    digest = hashlib.sha256(data).hexdigest()
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return digest


def receipt_path(models_dir, name: str) -> pathlib.Path:
    """The sha256 receipt sidecar for a saved model (G2/ADR-0030)."""
    return pathlib.Path(models_dir) / f"{_safe_name(name)}.json.sha256"


def read_receipt(models_dir, name: str) -> str | None:
    """The recorded sha256 of a saved model file, or ``None`` (G2/ADR-0030)."""
    path = receipt_path(models_dir, name)
    if not path.is_file():
        return None
    try:
        return path.read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


def save_model(model: dict, models_dir, name: str) -> tuple[pathlib.Path, str]:
    directory = pathlib.Path(models_dir)
    directory.mkdir(parents=True, exist_ok=True)
    data = normalize(model)
    digest = model_hash(data)
    path = directory / f"{_safe_name(name)}.json"
    file_sha = atomic_write(path, json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True))
    atomic_write(receipt_path(directory, name), file_sha + "\n")
    return path, digest


def migrate_legacy_names(models_dir) -> list[str]:
    """Rename a legacy `<name>.git.json` to `<name>.json` when the target is free.

    Repository names used to keep their `.git` suffix, so a model could be stored
    as `repo.git.json` while later runs wrote `repo.json`, leaving the old file as
    an orphaned duplicate. This is a one-time, explicit migration: it only
    **renames**, and only when the new name is not taken — it never deletes, so a
    model that is legitimately called `<name>.git` cannot be destroyed.
    """
    directory = pathlib.Path(models_dir)
    if not directory.is_dir():
        return []
    moved: list[str] = []
    for legacy in sorted(directory.glob("*.git.json")):
        target = legacy.with_name(legacy.name[: -len(".git.json")] + ".json")
        if target.exists() or target == legacy:
            continue
        try:
            legacy.rename(target)
        except OSError:
            continue
        moved.append(target.name[: -len(".json")])
    return moved


def list_models(models_dir) -> list[dict]:
    directory = pathlib.Path(models_dir)
    out: list[dict] = []
    if directory.exists():
        for path in sorted(directory.glob("*.json")):
            try:
                model = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            out.append({
                "name": path.stem,
                "hash": model_hash(model),
                "nodes": len(model.get("nodes", [])),
                "edges": len(model.get("edges", [])),
            })
    return out


def load_model(models_dir, name: str) -> dict | None:
    path = pathlib.Path(models_dir) / f"{_safe_name(name)}.json"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def delete_model(models_dir, name: str) -> bool:
    """Remove a saved model file (and its receipt). Returns True when a file was removed."""
    path = pathlib.Path(models_dir) / f"{_safe_name(name)}.json"
    if not path.exists():
        return False
    try:
        path.unlink()
    except OSError:
        return False
    try:
        receipt_path(models_dir, name).unlink()
    except OSError:
        pass
    return True
