# Агент реконструкции ArchIDE: промпты и логика обнаружения/исправления ошибок

Отдельный (внерелизный) документ. Описывает, как работает **агент реконструкции**: его
режимы, тексты промптов, логику обнаружения и исправления ошибок, а также **коррекцию
неверных правок, сделанных человеком**. Подробный концепт нового агента — в [`INTERNAL_AGENT_CONCEPT.md`](INTERNAL_AGENT_CONCEPT.md).
Общая модель — в [`GRAPH_MODEL.md`](GRAPH_MODEL.md).

> Примечание (R11/A1.1): stateless `/api/validate` сделан доступным агенту без OIDC-сессии,
> поэтому описанный ниже fallback «formal validator unreachable (401) → weaker local
> validator» больше не срабатывает — агент валидируется единым формальным валидатором.

---

## 1. Роль и режимы агента

Один и тот же агент (встроенный `builtin` или внешний CLI в песочнице) вызывается в
нескольких режимах, различающихся **промптом и материалом**:

| Режим | Промпт | Материал | Результат |
|---|---|---|---|
| `code` | `SYSTEM_PROMPT` (+pass 1) | исходный код | базовый C4-граф (структура) |
| `docs` | `SYSTEM_PROMPT` (+ «это документация») | документация | граф по докам → слияние/отклонения |
| `design` | `DESIGN_PROMPT` | описание + документы | полный граф по описанию (с нуля) |
| `aspect:<A>` | `ASPECT_PROMPT` | релевантные источники аспекта | только новые элементы аспекта A |
| `reconcile` | `RECONCILE_PROMPT` | текущий граф + источники | заполнение evidence/связей |

Управляет этим хост-раннер (`backend/runner.py`), а сам диалог ведёт `agent.Session`
(одна непрерывная беседа на набор материала).

## 2. Общая схема прогона

```mermaid
graph LR
  Repo["Репо/доки: collect → compress"] --> S0["Сессия агента (источники один раз)"]
  S0 --> Base["pass 1: base (`SYSTEM_PROMPT`/`DESIGN_PROMPT`)"]
  Base --> Extract["aspect-aware extraction (эвристики)"]
  Extract --> Passes["аспект-проходы (`ASPECT_PROMPT`) → enforce_aspect → validate → rollback"]
  Passes --> Recon["reconcile (`RECONCILE_PROMPT`) → apply_correction → validate"]
  Recon --> DocsP["pass 2: docs → merge + отклонения"]
  DocsP --> Model["Модель (валидная)"]
  S0 -. lease .-> GW["LLM-шлюз"] --> LLM[(LLM)]
```

Ключевое: **источники отправляются один раз** (Session), каждый следующий шаг — короткое
сообщение в той же беседе (для локального сервера это ещё и prompt-cache).

## 3. Промпты (тексты из `backend/prompt.py`)

### 3.1 Базовый системный промпт реконструкции (`SYSTEM_PROMPT`)

```text
You are an architecture reconstruction agent for ArchIDE.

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
```

К промпту добавляется блок **Constraints** (бюджет контекста/стратегия сжатия) и блок
**Validation** (см. ниже).

### 3.2 Блок формальной валидации (`_validation_block`)

```text
## Validation (required before returning)

You MUST formally validate the graph before returning it and fix every error.

Rules the graph must satisfy:
- exactly one root node of type `System` with `parent: null`;
- containment (`parent`) forms a tree: every non-root parent exists in `nodes`;
- every edge `source`/`target` references an existing node id;
- `type` is one of the allowed node/edge types listed above.

A validation tool is available at the URL in the environment variable
`ARCHIDE_VALIDATE_URL`. POST {"graph": <your graph>} to it; it returns
{"validation": {"ok": <bool>, "errors": [...]}}, e.g.:

    curl -s -X POST "$ARCHIDE_VALIDATE_URL" -H 'Content-Type: application/json' -d @graph.json

Repeat the loop validate -> fix the reported errors -> validate again, up to
{max_repairs} times, until `ok` is true or no further progress is possible.
```

### 3.3 Промпт аспект-прохода (`ASPECT_PROMPT`)

```text
You are extending an EXISTING architecture graph with the `{aspect}` aspect.

You are given the current graph and the repository sources. Add ONLY `{aspect}`
elements: new nodes of type {types}, plus the edges that connect them ({edges}).

## Hard rules
1. Return the COMPLETE updated graph (all existing nodes and edges unchanged) as
   a single JSON object {{"nodes": [...], "edges": [...]}}.
2. Every NEW node must have one of these types: {types}.
3. Every NEW node's `parent` must be an id that already exists in the given graph.
   Do NOT re-parent, modify or delete existing nodes. Anchor each new node to the
   existing node the evidence belongs to; allowed anchor kinds: {anchors}
4. Do not duplicate ids; do not add nodes of other aspects.
5. Every new node/edge must carry `evidence` (source file paths).
6. Output ONLY the JSON object. No prose, no markdown fences.
{extra}

## Current graph
<<<GRAPH
{graph_json}
GRAPH>>>

Derive `{aspect}` strictly from the sources that follow.
```

Где `{extra}` — добавочные требования нотации (`ASPECT_EXTRA_FIELDS`), например:
- **behavior:** каждый `Transition` несёт `"from"`/`"to"` (имена/ids соединяемых состояний);
- **process:** при наличии ролей/команд добавить `Participant` (одна дорожка) и привязать
  к ним `Task`/`Activity`;
- **data:** при подразумеваемой кратности (коллекция/внешний ключ) добавить `"cardinality"`
  к ребру связи (`"1..N"`, `"0..1"`);
- **interface:** для payload'ов добавить `Message`/`SchemaRef`, привязанные к интерфейсу.

### 3.4 Промпт сверки/коррекции (`RECONCILE_PROMPT`, Ф3.9)

```text
You are repairing an EXISTING architecture graph.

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
```

### 3.5 Промпт синтеза с нуля (`DESIGN_PROMPT`, Ф8.4/Ф11)

```text
You are DESIGNING the architecture of a new system from its requirements.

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
6. cover EVERY aspect of the model, not only the structure ...
7. a system of realistic size: if the specification names containers, components,
   modules, roles, entities or processes, every one of them must appear in the graph;
8. CONNECT the structural elements ... A C4 diagram without such relations shows boxes with
   no connections, which is not an architecture.

Repair policy: up to {max_repairs} attempts. On each attempt output ONLY the JSON
object. There is no output file to write.

## Specification
```

### 3.6 Инструкция при невалидном ответе (`REPAIR_INSTRUCTION`, `agent/core.py`)

```text
Your previous answer was not a valid ArchIDE graph. Reply with ONLY a JSON
object of the form {"nodes": [ ... ], "edges": [ ... ]} where `nodes` is a
non-empty array. Every node needs `id` and `type`; every edge needs `source`,
`target` and `type`. No prose, no markdown fences.
```

## 4. Логика обнаружения ошибок

Ошибки ловятся на **трёх уровнях**, до того как граф станет моделью.

1. **Разбор ответа** (`agent/core.py`): `parse_graph` «терпелив» — ищет JSON в fenced-блоке,
   в сыром тексте и в срезе `{…}`, а `_find_graph` рекурсивно находит объект `{nodes,edges}`
   в любом вложении. `_normalize` выбрасывает узлы без `id` и рёбра без `source/target/type`.
   Если разобрать не удалось — понятная ошибка (пустой ответ/обрезка/лимит контекста).
2. **Формальная валидация**: `Session._validate` предпочитает **формальный валидатор хоста**
   (`POST /api/validate`, URL из `ARCHIDE_VALIDATE_URL`), и **падает** на слабый локальный
   валидатор-зеркало (`agent/core.validate_graph`) только если формальный недоступен (с
   записью в ленту). Локальное зеркало проверяет: типы из метамодели, дубликаты `id`,
   существование `parent`, ровно один корень `System`, существование концов рёбер, тип ребра.
3. **Хост-уровень** (`backend/runner.py`): аспект-проходы проверяются `enforce_aspect` и
   `graph_schema.validate_graph`; reconcile — `apply_correction` + `validate_graph`; по
   завершении — отчёт покрытия (`coverage_report`) и метрики (`evaluate.aspect_metrics`),
   отмечающие сирот и элементы без `evidence`.

## 5. Логика исправления ошибок (self-repair)

```mermaid
graph LR
  Call["LLM call"] --> Parse{"parse ok?"}
  Parse -->|no| Repair
  Parse -->|yes| Validate{"validate ok?"}
  Validate -->|no| Repair["assistant(prev) + user(REPAIR_INSTRUCTION + errors)"] --> Call
  Validate -->|yes| Accept["graph принят"]
  Repair -->|attempt > max_repairs| Fail["ValueError (со сниппетом ответа)"]
```

- **Репейр-цикл** (`Session.ask`): до `max_repairs` (по умолчанию 3) попыток. Модели
  возвращается её предыдущий ответ (`assistant`) + сообщение `user` с `REPAIR_INSTRUCTION`
  и **списком ошибок** (до 12) → повтор. Каждая попытка и ошибки видны в ленте.
- **Урезание сессии** (Ф3.11, `Session._fit`): длинный прогон накапливает базовый промпт +
  проходы + репейры; контекст подрезается до бюджета — сохраняются **источники** и
  **последний запрос**, «середина» отбрасывается.
- **Аспект-проход как маленький проверяемый инкремент** (`enforce_aspect`): принимаются
  только новые узлы **типов аспекта**, привязанные к **существующим** родителям, и только
  разрешённые рёбра; затем формальная валидация; при невалидности — **откат** (граф не
  меняется). Срабатывают ограничители: `aspect_max_nodes` (growth cap, лишнее — в отчёт),
  `aspect_skip_existing` (уже покрытый аспект не пересобирается), `select_files` (Ф3.6 —
  проходу отдаются только релевантные источники).
- **Reconcile как неразрушающая коррекция** (`apply_correction`): принимаются **только**
  заполнение `evidence` и новые связи между существующими элементами; узлы **не удаляются,
  не переименовываются, не пере-родительствуются**, новые узлы игнорируются. Итог снова
  валидируется, иначе отклоняется.
- **Падение прохода не роняет прогон** — аспект/reconcile ловятся и логируются.
- **Resume** (Ф3.7): прогон можно начать от сохранённой модели (базовый проход пропускается).

## 6. Коррекция неверных правок, сделанных человеком

Человек правит модель через UI/чат — и его ошибки ловятся **до** сохранения, а не постфактум.

1. **Edit gate** (`backend/edit.py`): правка транзакционна; результат проверяется формально,
   и **невалидная правка отклоняется (422)**. Опционально — **auto-repair** висячих ссылок
   (напр., обнуление «висячего» `parent`). Проверка `expected_hash` не даёт затереть чужую
   параллельную правку.
2. **Декларативные ограничения** (`constraints.py`): `require_evidence`, `forbid_edge`,
   `require_edge`, `require_parent` (severity `error` блокирует, `warn` предупреждает).
   Нарушения показываются (Problems/Validation).
3. **Независимый reviewer** (`review.py`): поверх формальной валидации ищет `dangling_parent`,
   элементы без `evidence`, нарушения ограничений и **непокрытые требования** и **предлагает
   правки** (`update_node`/`remove_edge` и т.п.).
4. **Reconciler** (`review.reconcile`): применяет предложения **через gate** и сообщает
   **сходимость** (`divergences before → after`), т.е. реально ли стало лучше.
5. **Quick-fix в Problems** (UX-2): `Fix`/`Alt+Enter` применяет детерминированные правки
   (напр., удаление запрещённого ребра) **через тот же gate**.
6. **Гарантия неразрушающего исправления**: и reconcile-промпт, и `apply_correction`, и
   gate по построению **не позволяют** агенту снести/переименовать существующее; «исправляя»,
   агент может лишь **добавить оправданное источниками** или предложить правку, которая
   применяется, только если валидна.

## 7. Гарантии и границы

- **Достоверность** обеспечивается каскадом: defensive-парсинг → формальная валидация →
  инкрементальные проверяемые проходы с откатом → неразрушающая сверка → gate на любых
  правках. Ошибка на любом шаге не «просочится» в модель.
- **Что не гарантируется**: качество самого инференса (полнота/правильность выбора
  элементов) и истинность содержимого документов (для RAG — см. `GRAPH_MODEL.md` §8).
  Агент может предложить неполный граф — это видно по покрытию и отклонениям, а не молча
  принимается.
- **Наблюдаемость**: каждый шаг (вызов, репейр, откат, покрытие, пропуски, лимиты) пишется
  в ленту прогона; ответы и reasoning доступны в UI.
