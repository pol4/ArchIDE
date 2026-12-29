"""Prompt builder for the architecture reconstruction agent.

The prompt encodes the ArchIDE metamodel subset so that any OpenAI-compatible
model (or CLI agent) can produce a valid graph, plus the context constraints and
(optionally) an output-path instruction for file-writing CLI agents.
"""
from __future__ import annotations

EDGE_RULES = (
    "## Edge endpoint rules (a graph that violates these is rejected)\n"
    "- `contains` — use the node `parent` field, not an edge.\n"
    "- `depends_on` — any node -> any node.\n"
    "- `reads`/`writes` — must involve a `DataEntity` or `DataStore`.\n"
    "- `exposes` — System/Container/Component -> `Interface`.\n"
    "- `implements`/`realizes` — `Component` -> `Interface`.\n"
    "- `flows_to` — both endpoints must be data/process (DataStore/DataEntity/Process/Activity/Component).\n"
    "- `emits` — `Transition`/`State`/`StateMachine` -> `Event`.\n"
    "- `allowed` — `Role`/`Permission` -> `Operation`/`Interface`.\n"
    "- `governs` — source must be a `Policy`.\n"
    "- `aggregates` — target must be an `AggregationInterface`.\n"
    "- `satisfies`/`constrains`/`verifies` — must involve a `Requirement`.\n"
    "- `calls`/`publishes`/`subscribes`/`consumes` — any structural/interface node -> any.\n"
)


SYSTEM_PROMPT = """You are an architecture reconstruction agent for ArchIDE.
Your job: reconstruct the system architecture **strictly from the source code**.
Derive every node and edge from concrete code artifacts - modules, packages,
entry points, imports, class/function declarations, configuration and manifests.
Do NOT infer structure from prose or from directory names alone; documentation is
not provided and must not be invented.

## Model shape

Return a single JSON object with two arrays: `nodes` and `edges`.

Each NODE has:
  - id:          stable string id, e.g. "container://app/api" (scheme://path)
  - type:        one of System, Container, Component, Module, ExternalSystem,
                 Actor, Interface, DataStore, DataEntity
  - name:        short human name
  - parent:      id of the containing node, or null for the root System
  - description: one sentence about responsibility
  - evidence:    array of source file paths that justify this node
  - group:       optional C4 zone (subsystem / trust zone / layer), e.g.
                 "Control plane"; groups same-level siblings into one visual
                 boundary. Omit when the element has no meaningful zone.

Each EDGE has:
  - source:      node id
  - target:      node id
  - type:        one of contains, depends_on, calls, publishes, subscribes,
                 reads, writes, exposes, consumes, implements, aggregates
  - description: optional one-line justification
  - evidence:    optional array of source file paths

## Rules

1. There is exactly ONE root node of type `System` with `parent: null`.
2. Containment (`parent`) forms a strict tree (C4-like levels):
   System -> Container -> Component -> Module.
3. Every non-root node has a `parent` that exists in `nodes`.
4. All edge `source`/`target` ids must exist in `nodes`.
5. Prefer few, meaningful nodes over exhaustive lists. Group by responsibility.
5b. Set a truthful `group` (C4 zone) on containers/components that belong to a
   named subsystem / trust zone / layer (e.g. "Control plane", "Sandbox"),
   inferred from manifests, namespaces or docs; leave it empty when unclear.
6. External systems, actors, data stores and interfaces are nodes too.
7. Every node should carry `evidence` (source file paths).
8. Output ONLY the JSON object. No prose, no markdown fences.
9. Base CONTAINERS on real runtime/deployable units (entry points, services,
   packages/workspaces; manifests such as package.json, pyproject.toml, go.mod,
   Dockerfile) - not on top-level folders alone.
10. Base COMPONENTS on cohesive code units that actually exist (modules, classes,
    packages) and are referenced by imports.
11. Derive EDGES from real imports / calls / configuration references between
    those units, not from their names.
12. `evidence` MUST list the actual source file paths that justify each node.
"""


def _constraints_block(constraints: dict | None) -> str:
    if not constraints:
        return ""
    max_chars = constraints.get("max_chars")
    compress_at = constraints.get("compress_at")
    strategy = constraints.get("strategy")
    files = constraints.get("files")
    lines = [
        "## Constraints",
        f"- Context budget: at most {max_chars} characters of source "
        f"(compression threshold {compress_at}, strategy `{strategy}`).",
        f"- The repository provided to you has already been reduced to fit this "
        f"budget; do not request additional files outside it.",
    ]
    if files is not None:
        lines.append(f"- Source files provided: {files}.")
    lines.append("- Stay within these limits; prefer summarizing over expanding.")
    return "\n".join(lines)


def _validation_block(max_repairs: int) -> str:
    return (
        "## Validation (required before returning)\n\n"
        "You MUST formally validate the graph before returning it and fix every error.\n\n"
        "Rules the graph must satisfy:\n"
        "- exactly one root node of type `System` with `parent: null`;\n"
        "- containment (`parent`) forms a tree: every non-root parent exists in `nodes`;\n"
        "- every edge `source`/`target` references an existing node id;\n"
        "- `type` is one of the allowed node/edge types listed above.\n\n"
        "A validation tool is available at the URL in the environment variable\n"
        "`ARCHIDE_VALIDATE_URL`. POST `{\"graph\": <your graph>}` to it; it returns\n"
        "`{\"validation\": {\"ok\": <bool>, \"errors\": [...]}}`, e.g.:\n\n"
        "    curl -s -X POST \"$ARCHIDE_VALIDATE_URL\" "
        "-H 'Content-Type: application/json' -d @graph.json\n\n"
        f"Repeat the loop validate -> fix the reported errors -> validate again, up to "
        f"{max_repairs} times, until `ok` is true or no further progress is possible."
    )


ASPECT_PROMPT = """You are extending an EXISTING architecture graph with the `{aspect}` aspect.

You are given the current graph and the repository sources. Add ONLY `{aspect}`
elements: new nodes of type {types}, plus the edges that connect them ({edges}).

## Hard rules
1. Return the COMPLETE updated graph (all existing nodes and edges unchanged) as a
   single JSON object {{"nodes": [...], "edges": [...]}}.
2. Every NEW node must have one of these types: {types}.
3. Every NEW node's `parent` must be an id that already exists in the given graph.
   Do NOT re-parent, modify or delete existing nodes. Anchor each new node to the
   existing node its evidence belongs to; allowed anchor kinds: {anchors}
4. The structural nodes in <<<GRAPH>>> (System/Container/Component/Module) are CONTEXT:
   keep them unchanged, but do NOT add them as `{aspect}` elements; they anchor your
   new nodes.
5. You MUST add at least one `{aspect}` node whenever the sources contain evidence for
   it (see "What to look for"). Returning the graph unchanged is a failure.
6. Every new node/edge must carry `evidence` (source file paths).
7. Output ONLY the JSON object. No prose, no markdown fences.
{extra}

## Current graph
<<<GRAPH
{graph_json}
GRAPH>>>

Derive `{aspect}` strictly from the sources that follow."""


def directory_structure(files) -> str:
    """A directory tree of the provided files, so structure precedes contents.

    Seeing the tree first lets the model reason about the project's shape before it
    reads file bodies (the same "structure first" idea as Repomix's output; G1).
    """
    tree: dict = {}
    for path, _content in files:
        node = tree
        for part in str(path).split("/"):
            node = node.setdefault(part, {})
    lines: list[str] = []

    def walk(node: dict, prefix: str) -> None:
        items = sorted(node.items())
        for index, (name, child) in enumerate(items):
            last = index == len(items) - 1
            lines.append(f"{prefix}{'└── ' if last else '├── '}{name}")
            walk(child, prefix + ("    " if last else "│   "))

    walk(tree, "")
    return "\n".join(lines)


def _sources_block(files, max_chars: int = 60000) -> str:
    if not files:
        return ""
    parts = ["\n## Repository structure", "```", directory_structure(files), "```",
             "\n## Relevant sources for this aspect", ""]
    total = 0
    for path, content in files:
        block = f"### FILE: {path}\n```\n{content}\n```"
        if total and total + len(block) > max_chars:
            break
        parts.append(block)
        total += len(block)
    return "\n".join(parts)


# Extra fields each notation needs from the model (Ф2.14).
ASPECT_EXTRA_FIELDS = {
    "behavior": '- Every `Transition` node MUST also carry `"from"` and `"to"` — the state names\n'
                '  (or ids) it connects — in addition to its `name` (e.g. name "start_flow", from "Created",\n'
                '  to "Running").',
    "process": '- When the sources name teams/roles/systems that perform the steps, add `Participant`\n'
               '  nodes (one per lane) and set each `Task`/`Activity` `parent` to its participant.',
    "data": '- When the sources imply a relationship multiplicity (a collection, a foreign key, an\n'
            '  optional field), add `"cardinality"` to the relationship edge, e.g. "1..N" or "0..1".',
    "interface": '- For request/response payloads add `Message`/`SchemaRef` nodes anchored to the interface.',
}

# R36: per-aspect "what to look for" hints — steer weaker models to produce the
# *aspect's* nodes from concrete source evidence instead of re-emitting the structure.
ASPECT_HINTS = {
    "interface": ("Look for HTTP routes/endpoints, RPC/handler function signatures, request/response "
                  "payloads, CLI commands, message/schema types. Create `Interface` (+ `Operation`/"
                  "`Message`/`SchemaRef`) nodes anchored to the Component/Container that exposes them, "
                  "and `exposes`/`consumes` edges."),
    "data": ("Look for DB tables/ORM models, migrations, files persisted to disk, in-memory stores, "
             "caches, queues/topics. Create `DataStore`/`DataEntity`/`Attribute` nodes and `reads`/`writes` "
             "edges from the code that touches them."),
    "behavior": ("Look for state fields, status enums, status machines, retry/lifecycle/backoff logic. "
                 "Create `StateMachine`/`State`/`Transition`/`Event` nodes and `emits` edges "
                 "(each `Transition` needs `from`/`to`)."),
    "process": ("Look for workflows, pipelines, background jobs, scheduled tasks, queues, step sequences. "
                "Create `Process`/`Activity`/`Task`/`Gateway`/`Participant` nodes and `flows_to` edges."),
    "access": ("Look for authentication/authorization, roles/permissions/policies, OIDC/RBAC, secret "
               "handling. Create `Role`/`Permission`/`Policy` nodes and `allowed`/`governs` edges."),
    "deployment": ("Look for Dockerfile, docker-compose, Kubernetes/Helm manifests, environment variables, "
                   "hosts, ports, volumes, runtimes. Create `Node`/`Environment`/`Runtime`/`InfraResource` "
                   "nodes and `deployed_on` edges."),
    "quality": ("Look for NFRs/SLOs, latency budgets, timeouts, limits, quotas and other constraints in "
                "code/config. Create `NFR`/`SLO`/`Constraint` nodes and `constrains` edges."),
    "aggregation": ("Look for facades, API gateways, aggregation/edge points that group several APIs. "
                    "Create `AggregationInterface` nodes and `aggregates` edges."),
    "crosscutting": ("Look for capabilities, key decisions (ADRs), requirements, generated artifacts, "
                     "agents. Create `Capability`/`Decision`/`Requirement`/`Artifact`/`Agent` nodes and "
                     "`satisfies`/`derived_from` edges."),
}


def build_aspect_prompt(repo_name: str, aspect: str, node_types, edge_types, anchors,
                        graph_json: str, max_repairs: int = 3, relevant_sources=None,
                        retrieval: bool = False, scope: str | None = None) -> str:
    """Prompt for one sequential aspect pass (Ф3.5).

    `relevant_sources` (Ф3.6) carries only the files that matter for this aspect,
    so the prompt does not repeat the whole repository on every pass.

    `scope` (H2) is the C4 scope (a node id) the pass works on: with it the pass
    adds elements only inside that subtree, and `graph_json` is a *bounded*
    `scope_summary` — never the whole graph.
    """
    type_list = ", ".join(sorted(node_types))
    edge_list = ", ".join(sorted(edge_types)) or "owns, anchored_to"
    anchor_list = "; ".join(f"{t} -> {', '.join(sorted(a))}" for t, a in sorted(anchors.items())) or "any existing node"
    body = ASPECT_PROMPT.format(aspect=aspect, types=type_list, edges=edge_list,
                                anchors=anchor_list, graph_json=graph_json,
                                extra=ASPECT_EXTRA_FIELDS.get(aspect, ""))
    scope_line = ""
    if scope:
        scope_line = (f"## Scope (C4)\nWork ONLY inside the scope `{scope}`: anchor every new "
                      f"element to a node of this scope (or its ancestors) and add nothing outside it.\n\n")
    head = (f"{body}\n\n## What to look for in this aspect\n"
            f"{ASPECT_HINTS.get(aspect, '')}\n\n{EDGE_RULES}\n{scope_line}"
            f"## Target repository\nName: {repo_name}\n")
    if retrieval:
        return (head + "## How to work\n"
                "The sources are NOT inlined. Inspect them with the tools "
                "(`repo_map`, `read`, `search`, `symbol_def`/`symbol_ref`, `deps`) and "
                'reply with ONLY the graph JSON {"nodes": [...], "edges": [...]}.')
    return head + _sources_block(relevant_sources)


RECONCILE_PROMPT = """You are repairing an EXISTING architecture graph.

Some elements have no relationships and/or no `evidence`. Using the repository
sources already provided, return the COMPLETE graph with:

1. `evidence` filled in for the listed elements (real source file paths), and
2. relationships added ONLY where the sources justify them (every new edge needs
   `source`, `target` and `type`, and both ids must already exist).

## Hard rules
- Do NOT remove, rename or re-parent any existing element; keep every id.
- Do NOT add new nodes.
- Output ONLY the JSON object {{"nodes": [...], "edges": [...]}}.

## Reconciliation
Elements without `evidence`: {no_evidence}
Elements without any relationship: {no_edges}

## Current graph
<<<GRAPH
{graph_json}
GRAPH>>>
"""


def build_reconcile_prompt(graph: dict, gaps: dict) -> str:
    """Prompt for the reconciliation/correction step (Ф3.9)."""
    from .aspect_pass import graph_summary

    return RECONCILE_PROMPT.format(
        no_evidence=", ".join(gaps.get("no_evidence") or []) or "—",
        no_edges=", ".join(gaps.get("no_edges") or []) or "—",
        graph_json=graph_summary(graph),
    )


DESIGN_PROMPT = """You are DESIGNING the architecture of a new system from its requirements.

There is no source code yet: the material below is the specification (ТЗ,
requirements, notes). Derive the architecture the system SHOULD have and return
it as a single JSON object {{"nodes": [...], "edges": [...]}}.

Rules (same as for reconstruction):
1. exactly one root `System` node (parent null); every other node has a `parent`
   that exists in the graph and satisfies the anchor rules of its type;
2. node ids are stable URIs (`component://...`, `iface://...`, `data://...`, …);
3. every node carries `description` and `evidence` — for a design the evidence is
   the document/section the element comes from;
4. edges use the metamodel edge types; no dangling endpoints;
5. build the FULL C4 hierarchy, all four levels:
   L1 `System` (exactly one root) -> L2 `Container` -> L3 `Component` -> L4 `Module`;
   `Person`, `ExternalSystem` and `Node` sit next to the system;
6. cover EVERY aspect of the model, not only the structure:
   `interface` (interfaces and operations), `data` (entities, stores, attributes),
   `behaviour` (state machines, states, transitions), `process` (processes,
   activities, tasks, gateways), `deployment` (nodes, environments, runtimes),
   `access` (roles, permissions, policies), `quality` (requirements, NFR, SLO,
   constraints) and `crosscutting` where the specification calls for it;
7. a system of realistic size: if the specification names containers, components,
   modules, roles, entities or processes, every one of them must appear in the graph;
8. CONNECT the structural elements to each other where the specification implies
   interaction: user interface -> service (`calls`), service -> database/queue
   (`depends_on`, `publishes`, `subscribes`), service -> external system
   (`calls`, `depends_on`). A C4 diagram without such relations shows boxes with
   no connections, which is not an architecture.

Repair policy: up to {max_repairs} attempts. On each attempt output ONLY the JSON
object. There is no output file to write.

## Specification
"""


def build_design_prompt(repo_name: str, constraints, max_repairs: int) -> str:
    """Prompt for a documentation-only base pass (Ф8.4, design mode)."""
    budget = constraints.get("max_chars", 400000) if isinstance(constraints, dict) else 400000
    return (DESIGN_PROMPT.format(max_repairs=max_repairs)
            + "\n" + EDGE_RULES
            + f"\nTarget system name: {repo_name}\nBudget: {budget} chars of material.\n")


def build_prompt(
    repo_name: str,
    constraints: dict | None = None,
    output_path: str | None = None,
    max_repairs: int = 3,
    source: str = "code",
) -> str:
    parts = [SYSTEM_PROMPT, EDGE_RULES, f"\n## Target repository\nName: {repo_name}"]
    block = _constraints_block(constraints)
    if block:
        parts.append("\n" + block)
    parts.append("\n" + _validation_block(max_repairs))
    if source == "docs":
        parts.append(
            "\nThe material provided is the project DOCUMENTATION. Reconstruct the "
            "architecture as described in the documentation (use its stated components, "
            "services and relationships)."
        )
    else:
        parts.append(
            "\nThe material provided is SOURCE CODE. Base the graph strictly on it."
        )
    parts.append("\nReconstruct the architecture graph for the repository whose files follow.")
    if output_path:
        parts.append(
            f"\nWrite the resulting JSON object to the file `{output_path}` "
            f"(create parent directories if needed). Also print nothing else."
        )
    else:
        parts.append("Respond with the JSON object only.")
    return "\n".join(parts)
