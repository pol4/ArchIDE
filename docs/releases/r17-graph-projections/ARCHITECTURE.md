# R17 · Диаграммы как проекции графа

> Связанные: [ADR-0022](../../adr/ADR-0022-graph-projections-and-intent-edits.md),
> [ADR-0002](../../adr/ADR-0002-model-as-source-of-truth.md),
> [ADR-0011](../../adr/ADR-0011-edit-gate.md), [`../../GRAPH_MODEL.md`](../../GRAPH_MODEL.md),
> [`../../ROADMAP.md`](../../ROADMAP.md) (§F).

## 1. Инвариант (цепочка доверия)

```
код/документация → граф (evidence + RAG-заземление) → диаграммы
```

Ни один рендер не читает исходники/документы **напрямую** — только граф (модель, загруженную по
API). Диаграмма — проекция; правка диаграммы — тоже путь в граф (через edit gate), а не правка
самой картинки.

## 2. R17.1 — редактируемый C4-уровень (реализовано)

- **Один источник вида для обоих рендеров.** Селектор уровня над экраном (`#level-jump`) и окно
  уровней (`#lvl-up`/`#lvl-down`) дают **один и тот же** набор элементов SVG-графу (`drawPane`) и
  Mermaid (`c4MermaidView` → `toMermaidC4`). «Целый уровень» = узлы с абсолютной глубиной, равной
  выбранной (с учётом фильтров источника и активных аспектов); «auto» — вид по умолчанию (R15).
- **Правки — инструкцией.** Выделение задаёт субъект, изменение вводится командой (детерминированная
  грамматика `add <Type> <id> [under <parent>]` / `remove <id>`; агент — для нечётких). Всё идёт
  через **edit gate** (`POST /api/models/<name>/edit`, validate + referential actions + `auto_repair`)
  → граф → перепроекция. Диаграмма обновляется, граф остаётся единственным источником.

## 3. Тесты (`tests/browser/test_ui.mjs`, `runC4LevelView`)

- `R17.1 the SVG C4 level selector shows one whole level` — SVG-рендер на уровне L2 даёт контейнеры.
- `R17.1 the Mermaid C4 honors the level selector (L2 = the whole container level)`.
- `R17.1 both C4 renderers agree on the L3 (component) level` — SVG и Mermaid дают один набор.
- `R17.1 an instruction edit on the C4 view is persisted to the graph and re-projected` — `add …` →
  граф сохранён → диаграмма показывает новый узел.

## 4. R17.2 — дерево «C4 entities» как навигатор (реализовано)

- Клик по сущности в дереве (`#tree-body`) → **выделение на диаграмме** (`state.selected` →
  `rect.sel-node` в SVG-рендере).
- Если сущности **нет на текущем виде/уровне** — `navigateToNode()` открывает вид/уровень, где она
  есть (для структурного узла — C4-вид с фокусом на родителе и авто-уровнем; для аспектного — его
  аспект-диаграмма), затем выделяет.
- **Обратная синхронизация:** `render()` вызывает `syncTreeSelection()` — активный пункт дерева
  следует за `state.selected` (в т.ч. при выборе на диаграмме).
- Видимость определяется по `state._visibleIds`, который проставляют оба C4-рендера (`drawPane`,
  `renderC4Mermaid`).
- **Крупные модели:** дерево строится от **всех** корней (System первым, затем внешние), с ограничением
  глубины (≤3) и на общее число пунктов (≤600) — иначе на реальном графе (942 узла) показывался лишь
  один корневой лист. Тест `runTreeMultiRoot`.
- **Читаемость крупных диаграмм:** нотация рисует ≤ `NOTATION_CAP` (60) элементов и добавляет пометку
  «+N more — select an element in the tree to scope» (остальное достижимо выбором узла в дереве/сменой
  режима), вместо сжатия «в кашу». Тест `runBigAspectBound`.
- **Дерево сущностей:** структурный каркас (System/Container/Component/Module/Actor/ExternalSystem) идёт
  первым среди детей — на реальной модели к System привязаны сотни аспектных узлов. Тест `runTreeOrder`.

## 5. R17.3 — верхняя строка = эталонный состав диаграмм (реализовано)

- `VIEW_ORDER`/`VIEW_LABELS` приведены к эталонному составу (метамодель + нотации + MLScan):
  **C4, Interfaces, Data, States, Processes, Deployment, Access, Quality, Aggregation, Traceability**
  (`crosscutting` → «Traceability» — требования/решения и их трассируемость).
- Каждая вкладка открывает **свою нотацию по умолчанию** (`canvasModeFor` → `ASPECT_DEFAULT_MODE`:
  ER для Data, States для Behavior, BPMN для Processes, Tree для Deployment, Table для Access/Quality,
  **Traceability**-матрица для Crosscutting); «Graph» остаётся отдельным режимом.
- **Traceability** — матрица `rTrace`: строки «источник → link → цель» из crosscutting-рёбер графа.
- Тесты: `runTopRow` (имена/порядок + нотация во вкладке), `runTraceability` (матрица из графа + режим).

## 6. R17.4 / R17.5 — инварианты (зафиксированы тестом `runTrustChain`)

- **R17.4 «диаграмма — проекция графа».** Каждая нарисованная сущность существует в модели
  (проверка: множество `#canvas g[data-node-id]` ⊆ узлов `GET /api/models/<n>`); рендер-пути
  (`drawPane`, `drawCanvasNotation`, `renderC4Mermaid`) читают только `state.graph`.
- **R17.5 «правка человека → граф».** Корректная инструкция-правка сохраняется в граф через edit
  gate (round-trip: R17.1, `runChatEdit`); некорректная — отклоняется gate'ом с объяснением
  (`edit rejected: …`), граф не меняется.

## 7. R17.6 — грамматика инструкций-правок (реализовано)

Детерминированные команды (EN/RU), каждая → edit gate → граф → перепроекция:
- `rename <id> to <name>` / `переименуй <id> в <name>` → `update_node {patch:{name}}`;
- `retype <id> to <Type>` / `смени тип <id> в <Type>` → `update_node {patch:{type}}`;
- `connect <a> to <b> [as <type>]` / `свяжи <a> с <b>` → `add_edge` (по умолчанию `depends_on`).

Тесты: `runEditGrammar` (rename/retype/connect → граф + перепроекция).

## 8. Сквозной e2e

`bash tests/run_e2e.sh` → API и браузер (см. число проверок в отчёте о релизе).
