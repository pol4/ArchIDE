# R13 · Иерархическая агрегация C4

> Версия: R13 (2026-12-12, ✅ завершён: H1 ✓ H2 ✓ H3 ✓ H4 ✓). Связанные:
> [ADR-0018](../../adr/ADR-0018-hierarchical-c4-aggregation.md),
> [ADR-0016](../../adr/ADR-0016-agentic-aci-harness.md), [ADR-0017](../../adr/ADR-0017-c4-canvas-renderer.md),
> [`docs/GRAPH_MODEL.md`](../../GRAPH_MODEL.md).

## 1. Проблема

Реконструкция работала с графом **плоско**: аспект-проход отдавал агенту весь релевантный
граф. На реальной модели MLScan (~2400 узлов, 1556 `Operation`) аспект-промпт `interface`
достигал **620 000 символов**, и сессия молча обрезалась до бюджета (648 550 → 200 000).
C4 — иерархия, и анализ обязан работать уровнями: выделять части → агрегировать → соединять
агрегаты.

## 2. Решение (H1 + H2 — сделано)

### H1 — модель scope (`backend/scope.py`)

- `level_of(node)` — уровень C4 (`System/Actor/ExternalSystem`=1 … `Module`=4).
- `scope_ids` / `ancestor_ids` / `children_of` / `scopes_at_level` — поддерево и родословная.
- `scope_summary(graph, root, max_children, max_chars, keep_types)` — **bounded** `{nodes,edges}`:
  корень области + предки + **прямые** дети (с кэпом), фильтр по типам аспекта.
- `aggregate(graph, root)` — сворачивает область для родителя: счётчики детей и рёбра,
  свёрнутые к **границе** области (`boundary_edges` со счётчиком).

### H2 — scope-bounded аспект-проходы (`backend/runner.py`)

- Для каждого аспекта проход идёт **по областям**: `aspect_scopes(...)` даёт узлы-якоря
  (`Component`/`Container`/`System`, самый глубокий уровень), `scope_summary` ограничивает
  промпт.
- Вливание — прежним `enforce_aspect` (только новые узлы данного аспекта, привязка к
  существующему родителю, откат при невалидности).
- Параллельный путь (opt-in) — субагент на пару **`(аспект, scope)`**.

Настройки (`context`): `aspect_scope_max` (кол-во областей на аспект, по умолчанию 40),
`aspect_scope_chars` (бюджет сводки, 40000).

## 3. Покрытие тестами

- `H1 levels` / `scope_ids` / `scope_summary is bounded` / `scope_summary {nodes,edges}` /
  `aggregate boundary edge` — API-набор (`tests/api/test_api.py`).
- `H2 an aspect pass is scoped and bounded` — промпт области < 20k на большом графе.
- `R11/A4/H2 parallel scoped aspect subagents` — параллельный путь по парам `(аспект, scope)`.
- Регрессия: `Ф3.5`, `Ф3.6` (сводка только свои+якоря), `Ф3.10` — зелёные.
- Сквозной e2e: `bash tests/run_e2e.sh` → **PASS** (API 299/299, браузер 274/274).

### H3 — иерархический рендер (`frontend/app.js`, `frontend/render2d.js`)

- Селектор **уровня C4** (`#c4-level`: all / 1 System / 2 Container / 3 Component / 4 Module):
  `computeAggregate(graph, level, focus)` сворачивает модель к уровню, а рёбра — к агрегатам
  со счётчиком (`count`).
- **Дрилл-даун**: двойной клик по узлу с потомками — войти в область (её дети); `#c4-up` —
  на уровень вверх. Агрегированное ребро подписано `type ×count`.
- Скрытое a11y-зеркало сообщает контекст агрегации (`.mirror-scope`: `level: N` / `scope: …`)
  — для доступности и тестов.

### H4 — метрики агрегации (`backend/scope.py`, `backend/merge.py`)

- `scope.aggregation_metrics(graph)` — по каждому уровню C4: сколько узлов остаётся видимыми
  и во сколько рёбер сворачивается модель (`edges`/`raw_edges`/`collapsed`).
- `coverage_report` дополнен секцией `aggregation` (видна в UI-панели валидации).

## 4. Покрытие тестами

- API (`tests/api/test_api.py`): `H1 levels/scope_ids/scope_summary{bounded,{nodes,edges}}/aggregate`,
  `H2 an aspect pass is scoped and bounded`, `R11/A4/H2 parallel scoped aspect subagents`,
  `H4 aggregation metrics report the per-level collapse`, `H4 the coverage report carries the
  aggregation section`; регресс `Ф3.5/Ф3.6/Ф3.10`.
- Браузер (`tests/browser/test_ui.mjs`): `H3 hierarchy fixture saved`, `H3 level 2 …`,
  `H3 collapsed edges … count`, `H3 the a11y mirror reports the aggregation level`,
  `H3 drill-down … scope`, `H3 the a11y mirror reports the drilled-in scope`,
  `H3 drill up …`, `H3 "all levels" restores the flat view`.
- Полный e2e: `bash tests/run_e2e.sh` → **PASS** (API 301/301, браузер 282/282).
