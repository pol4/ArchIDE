[Русский](README.md) · **English**

# ArchIDE

**An IDE for the architecture graph, not for code.** A human and an agent work
with the architecture in a language they understand; code, diagrams and documents
are **projections** of a single model, not its source.

## Why: the next step after the IDE

The history of programming is the history of **raising the level of description**.
Each step did not replace the previous one — it removed one more layer of routine
from the person doing the work:

| Step | What the human describes | Who does the routine work |
|---|---|---|
| Machine code | processor instructions | — |
| Assembler | mnemonics | the assembler |
| High-level languages | algorithms and data structures | the compiler |
| IDE | code + navigation, refactoring, debugging | the compiler and the tooling |
| **ArchIDE** | **the architecture of the system** | **the LLM as the compiler** |

The assembler freed us from machine codes, the compiler from assembly, the IDE
from the mechanical work of editing text. But **a human still writes the code by
hand**: they design the system at the level of architecture and then translate
that architecture into code manually — the most expensive and least reversible
step in the whole cycle.

ArchIDE takes the next step: **the architecture description becomes the source**,
and the LLM becomes the **compiler** into high-level code. The architect states the
system as a graph (C4 spine, aspects, requirements, interfaces, data, states),
ArchIDE checks it for consistency, and a code-generating agent turns it into a
working repository — the way a compiler turns a program into machine code.

This is where the requirements that set ArchIDE apart from "chatting with an LLM"
come from:

- **The source must be checkable.** A program is checked by its compiler — an
  architecture is checked by a closed metamodel and a validator (types, anchors,
  cross-aspect edges, constraints) with a repair loop. A compiler that does not
  check its source is not a compiler.
- **You need debugging, not "it worked / it did not".** Hence aspect views and
  lenses, slices, C4 levels, the **graph diff "target ↔ result"** and an acceptance
  verdict — debugging tools for architecture, not for text.
- **You need traceability.** Every element knows its source (code, document, task
  statement), and the generated code carries signed markers — so you can prove that
  what was built is what was designed.
- **You need an IDE shell.** Command palette, element inspector, level navigation,
  aspect sub-tabs, the entity tree, visual editing, projects, history and the agent
  activity feed — what an architect actually works with every day.

That is why ArchIDE is an **IDE** and not a code generator: it gives architecture
what programming languages gained over decades — a level of description,
validation, debugging and tooling.

> The architecture is one typed graph. Code, diagrams and documents are views of
> that graph. An entity exists exactly once (one "home" place); everywhere else
> refers to it by a stable ID.

## Idea

- **Dynamic stability instead of a "perfect" ontology.** We do **not** try to build
  an absolutely universal architecture model for every possible system — that is
  unreachable. Instead: an **easily extensible graph** with simple rules, whose
  consistency is **checked and maintained by the agent** in an
  "observe → divergence → correct" loop. Not a perfect base construct, but a
  **dynamically stabilised** one.
- **One graph, not a pile of documents.** In a document-centric model the same
  meaning is duplicated and drifts apart; in a graph model the entity exists once
  and everything else is a reference.
- **A system of subgraphs.** Spine, aspects, aggregates, projections, slices,
  versions and external evidence are all subgraphs of one graph, related by the
  algebra `merge · common · minus · view · slice · agg · pin · changes`.
- **Spine (C4) + aspects.** C4 is the structural identity
  (System→Container→Component→Module). Behaviour, data, interfaces, processes,
  access and security are orthogonal **aspects** stretched over the same spine.
- **Projections, not artefacts.** A diagram or a specification is computed from the
  model — so it cannot "drift away" from it.
- **Agents work over bounded slices.** A bounded context slice is generated from the
  model for a specific task; the agent never sees the whole system.
- **Two-pass reconstruction.** First from **source code**, then a comparison against
  the **documentation**; the divergences (deviations) are shown explicitly together
  with their source.
- **Machine-enforced rigour, not discipline.** A closed metamodel + a validator + a
  repair loop; unforgeable traceability markers.

In depth: starting concept — [`docs/releases/r0-prototype/STARTING_CONCEPT.md`](docs/releases/r0-prototype/STARTING_CONCEPT.md) · releases from prototype to current — [`docs/RELEASES.md`](docs/RELEASES.md) · architecture decisions — [`docs/adr/`](docs/adr/README.md).

## Screenshots

End-to-end scenario: login → configure (model, limits) → new project → reconstruct
MLScan → agent events → the C4 model in the SVG graph and Mermaid with level switching,
entity navigation and a traceability diagram.

**System setup — model and limits** (agent, LLM model, mode, runner, context limits):

![Setup: model and limits](docs/screenshots/01-setup.png)

**Agent events during reconstruction** — the live feed (collect → seed → agent → validation → coverage → model saved):

![Agent events](docs/screenshots/02-events.png)

**The C4 model in Mermaid** (server-side MLScan model, zones + containers):

![C4 in Mermaid (light)](docs/screenshots/03-c4-mermaid-light.png)

**C4 in the SVG graph** (default renderer; the second is Mermaid) — the server-side MLScan model:

![C4 in the SVG graph](docs/screenshots/04-c4-svg.png)

**C4 levels** — Landscape → Container → Component, each level a different diagram:

![Container (L2)](docs/screenshots/05-c4-levels.png)

**Processes as a Mermaid `sequenceDiagram`** — the "Processes" view (Sequence mode): participants and messages:

![Processes → Mermaid sequenceDiagram](docs/screenshots/06-process-sequence.png)

**The "C4 entities" tree** — a navigator: picking an entity highlights it on the diagram (or opens the view/level that has it):

![C4 entities tree](docs/screenshots/07-c4-tree.png)

**Traceability diagram** — the Crosscutting view (Traceability notation): requirement/decision links to elements:

![Traceability diagram](docs/screenshots/08-traceability.png)

## Documentation

| Document | What it covers |
|---|---|
| [`docs/PROJECT_OVERVIEW.md`](docs/PROJECT_OVERVIEW.md) | **project overview**: idea, approach, architecture, results with screenshots, difficulties, next steps (Russian) |
| [`docs/ROADMAP.md`](docs/ROADMAP.md) | **roadmap**: priorities, statuses, done criteria (Russian) |
| [`docs/RELEASES.md`](docs/RELEASES.md) | **releases (index)**: R0 → current (R19) and next steps |
| [`docs/releases/`](docs/releases/r17-graph-projections/ARCHITECTURE.md) | **per-release directory**: `ARCHITECTURE.md`, `IMPLEMENTATION.md`, `NOTES.md` (R0…R19) |
| [`docs/releases/r0-prototype/STARTING_CONCEPT.md`](docs/releases/r0-prototype/STARTING_CONCEPT.md) | **starting concept (R0)**: the original idea |
| [`docs/adr/README.md`](docs/adr/README.md) | **architecture decision records (ADR-0001…0024)** |
| [`docs/GRAPH_MODEL.md`](docs/GRAPH_MODEL.md) | **graph model**: organisation, reconstruction, validation, synthesis; RAG integration and data trustworthiness (Russian) |
| [`docs/PRODUCT_CONCEPT.md`](docs/PRODUCT_CONCEPT.md) | **full product concept** and the staged development logic (Russian) |
| [`docs/RECONSTRUCTION_AGENT.md`](docs/RECONSTRUCTION_AGENT.md) | **reconstruction agent**: prompts, error detection/fixing, correcting human edits (Russian) |
| [`docs/INTERNAL_AGENT_CONCEPT.md`](docs/INTERNAL_AGENT_CONCEPT.md) | **new internal agent concept**: an ACI harness for graph/reconstruction/synthesis (Russian) |
| [`docs/ICEPANEL_C4_VISUAL.md`](docs/ICEPANEL_C4_VISUAL.md) | **IcePanel-like C4 visualisation**: primitives, interactions and the implemented variants (Russian) |
| [`archide-poc/README.md`](archide-poc/README.md) | PoC README: run, sandbox, gateway, agents |

## Current state (PoC)

Implemented in `archide-poc/`:

- **Agent management environment:** an agent registry (built-in + **Kilo Code CLI**)
  and execution in a **Docker sandbox without bind mounts** (an HTTP sandbox
  protocol).
- **LLM gateway:** agents talk through a gateway using **their own token**; the
  gateway injects the **real** inference key (the key never enters the container).
- **Observability:** a live activity feed (reasoning/logs/statuses), forced stop,
  asynchronous runs.
- **Shared volume** (a PVC analogue) for all agents; a context budget and
  **compression** (extract/truncate/drop).
- **Two-pass reconstruction** code → documentation with **merging and deviations**;
  validation on the host and inside the agent plus a repair loop (configurable
  number of attempts).
- **UI:** workspaces, command palette, inspector, entity tree, projects, agent feed;
  the graph level by level over C4 with breadcrumbs, zoom and source switching
  (all/code/docs).
- **C4 visualisation (R12–R17):** Structurizr-style views
  (`landscape`/`context`/`container`/`component` — one level per diagram, a scope
  boundary, externals outside, drill-down); C4 renderers are the **SVG graph**
  (default, level navigation) and **Mermaid** (`flowchart` + `subgraph` zones); the
  **SVG** also draws the aspect notations (ER/BPMN/state/tree/table/sequence/
  Traceability). The "C4 entities" tree is a navigator. The interactive canvas
  renderer was removed in **R16.4**.
- **Diagrams as graph projections (R17, ADR-0022):** a diagram edit is an
  **instruction** (`add`/`remove`/`rename`/`retype`/`connect`) through the edit gate
  → graph → re-projection.
- **Trustworthy service links (R18, ADR-0023):** reconstructed from **standard
  deployment artifacts** (`backend/relations.py`: env refs, NetworkPolicy,
  Ingress/Gateway, docker-compose); a trust filter drops uncorroborated edges.
- **GraphRAG (R19, ADR-0024):** documents are linked to graph nodes; a query finds
  entities → k-hop subgraph → hybrid retrieval (lexical + linked chunks) → the answer
  cites graph nodes and HMAC chunk markers; tokenisation covers Cyrillic and short IDs.

Not implemented yet (see [`docs/RELEASES.md`](docs/RELEASES.md) and the ADRs): parts
flagged as unfinished in the releases.

## Two deployment versions

The same code (`archide-poc/`) gives two versions — only the launch parameters differ:

- **Local station** — a single all-in-one Docker container (server + UI + in-process agent),
  `docker compose`, state on the `/data` volume.
- **Corporate** — the same image as a **platform tenant** (`farm`): GitOps/ArgoCD, digest
  images (Harbor + BuildKit), **Keycloak (OIDC)** login, **dedicated LLM inference by token**
  (key from Vault), a PVC for state.

Details — [`docs/PROJECT_OVERVIEW.md`](docs/PROJECT_OVERVIEW.md) ("Corporate version") and
[`deploy/README.md`](deploy/README.md).

## Quick start

There are no PyPI dependencies — the server and the agent run on the Python
standard library.

```bash
cd archide-poc
docker build -t archide-agent:latest agent/
docker build -t archide-kilo:latest agents/kilo/   # optional: Kilo Code CLI
./run.sh            # -> http://127.0.0.1:8000
```

Without Docker or an LLM: in the UI pick `mode = mock`, `runner = local` and the
whole pipeline runs without inference.

UI demo without a server: open `archide-poc/frontend/index.html?demo=1`
(`&mode=code|docs`, `&focus=<node-id>`).

## Tests (e2e)

End-to-end tests in two modes — **API** and
**browser** (headless Chrome, real user actions) — deterministic (mock/local +
stub docker, no real Docker or LLM):

```bash
bash tests/run_e2e.sh      # API + browser; prints E2E RESULT: PASS|FAIL
```

After any sufficiently large change the e2e run is mandatory (see [`AGENTS.md`](AGENTS.md)).

## Releases (short)

The project's history as a series of releases — from prototype (`R0`) to the
current version (`R19`): [`docs/RELEASES.md`](docs/RELEASES.md). Decisions —
[`docs/adr/`](docs/adr/README.md) (ADR-0001…0024).

## Repository layout

```
README.md            start page (Russian) · README.en.md — this English version
AGENTS.md            mandatory rules for the agent (e2e, tests, agreement)
docs/                project documentation
  RELEASES.md          release index (see docs/releases/)
  releases/            one directory per release: ARCHITECTURE.md · IMPLEMENTATION.md · NOTES.md
  adr/                 architecture decision records (ADR-0001…0024)
tests/               end-to-end tests (API + browser) + the run_e2e.sh orchestrator
archide-poc/         the working PoC (server, agents, UI)
  server.py          stdlib HTTP: UI + API + sandbox + LLM gateway
  backend/           model/validation/runner/merge/gateway/…
  agent/             the built-in agent (stdlib) + Dockerfile
  agents/kilo/       the Kilo Code CLI sandbox + Dockerfile
  frontend/          the UI (no build step) + C4 renderer (SVG graph · Mermaid) + SVG aspect notations
```

## Status

Proof of concept. Licence — see [LICENSE](LICENSE).
