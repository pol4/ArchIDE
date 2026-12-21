# ArchIDE — релизы (индекс)

История проекта как **последовательность релизов**. У каждого релиза — свой каталог
`docs/releases/<версия>/` с **ARCHITECTURE.md** (у ранних релизов — также
**IMPLEMENTATION.md** и **NOTES.md**) и связанными документами. Решения — в [`adr/`](adr/README.md).

## Таймлайн

```mermaid
graph LR
  R0["R0 Прототип<br/>2026-10-23"] --> R1["R1 Среда агентов"]
  R1 --> R2["R2 Модель и аспекты"]
  R2 --> R3["R3 Реконструкция"]
  R3 --> R4["R4 Правка"]
  R4 --> R5["R5 Генерация"]
  R5 --> R6["R6 Опыт/RAG/синтез/проекты"]
  R6 --> R7["R7 Развёртывание"]
  R7 --> R8["R8 Платформа farm"]
  R8 --> R9["R9 Визуал+пример"]
  R9 --> R10["R10 UI-редизайн"]
  R10 --> R11["R11 Внутренний агент (ACI)"]
  R11 --> R12["R12 C4 на canvas"]
  R12 --> R13["R13 Иерархия C4"]
  R13 --> R14["R14 Группировка C4"]
  R14 --> R15["R15 Structurizr-виды"]
  R15 --> R16["R16 Mermaid-C4"]
  R16 --> R17["R17 Проекции графа"]
  R17 --> R18["R18 Достоверные связи"]
  R18 --> R19["R19 Безопасность + GraphRAG<br/>= текущая версия"]
```

## Индекс релизов

| Релиз | Дата | Фаза | Каталог | Кратко |
|---|---|---|---|---|
| R0 | 2026-10-23 | Ф0 | [`r0-prototype`](releases/r0-prototype/ARCHITECTURE.md) | концепция + прототип «репозиторий → граф» |
| R1 | 2026-10-24 | Ф1 | [`r1-agent-environment`](releases/r1-agent-environment/ARCHITECTURE.md) | песочница, шлюз (lease), агенты, запуски, том |
| R2 | 2026-10-24 | Ф2 | [`r2-model-and-aspects`](releases/r2-model-and-aspects/ARCHITECTURE.md) | модель-хранилище, метамодель, аспекты, срезы |
| R3 | 2026-10-24 | Ф3 | [`r3-reconstruction`](releases/r3-reconstruction/ARCHITECTURE.md) | реконструкция код+доки, аспект-проходы |
| R4 | 2026-10-24 | Ф4 | [`r4-editing`](releases/r4-editing/ARCHITECTURE.md) | правка через gate, непротиворечивость |
| R5 | 2026-10-24 | Ф5 | [`r5-generation`](releases/r5-generation/ARCHITECTURE.md) | артефакты, метки, конформанс, приёмка |
| R6 | 2026-10-28 | Ф6–Ф11 | [`r6-experience-rag`](releases/r6-experience-rag/ARCHITECTURE.md) | опыт, RAG, синтез, проекты, UI аспектов |
| R7 | 2026-10-30 | — | [`r7-deployment`](releases/r7-deployment/ARCHITECTURE.md) | образ станции + Helm |
| R8 | 2026-11-05/06 | Ф12 | [`r8-platform-farm`](releases/r8-platform-farm/ARCHITECTURE.md) | тенант farm: OIDC, метрики, GitOps |
| **R9** | 2026-11-07/08 | — | [`r9-visual-example`](releases/r9-visual-example/ARCHITECTURE.md) | визуал C4 + пример MLScan |
| **R10** | 2026-11-27/28 | Ф9/UI | [`r10-ui-redesign`](releases/r10-ui-redesign/ARCHITECTURE.md) | области работы, консоль, split; проекты Close/Delete |
| **R11** | 2026-11-30 | Ф3/Ф11 | [`r11-internal-agent`](releases/r11-internal-agent/ARCHITECTURE.md) | **в работе (A1–A3 ✓; A4–A7)**: ACI tool-loop + repo-tools + режимы/permissions/бюджет/scripted; сид структуры и роутов; coverage-loop; **retrieval-first** (opt-in; флаг ретрива доходит до сессии — тест `R11 the local session receives the retrieval flag`); метрики (в т.ч. в `meta` прогона); параллельные subagents |
| **R12** | 2026-12-08 | UI/C4 | [`r12-c4-canvas`](releases/r12-c4-canvas/ARCHITECTURE.md) | **✅ завершён (V1–V4)**: C4 на canvas (карточки/связи, камера, drag/add/connect, детали, режимы, culling/LOD, a11y-зеркало) · ⚠️ **удалён в R16.4** (C4 = SVG-граф + Mermaid) |
| **R13** | 2026-12-12 | Ф3/UI | [`r13-hierarchical-aggregation`](releases/r13-hierarchical-aggregation/ARCHITECTURE.md) | **✅ завершён (H1–H4)**: иерархическая агрегация C4 — модель scope (`level/scope_summary/aggregate`), аспект-проходы **по областям** (bounded-промпт, 620k→~5k), рендер уровней + дрилл-даун + агрегация рёбер, метрики сворачивания по уровням; [ADR-0018](adr/ADR-0018-hierarchical-c4-aggregation.md) |
| **R14** | 2026-12-14 | UI/C4 | [`r14-c4-grouping`](releases/r14-c4-grouping/ARCHITECTURE.md) | **✅ завершён (G1–G4)**: группировка C4 (boundary-рамки по иерархии, cluster layout, auto-уровень); [ADR-0019](adr/ADR-0019-c4-boundary-grouping.md) |
| **R15** | 2026-12-14 | UI/C4 | [`r15-structurizr-views`](releases/r15-structurizr-views/ARCHITECTURE.md) | **✅ завершён**: визуализация по логике **Structurizr DSL** — представления (один уровень: landscape/context/container/component), scope-рамка + внешние снаружи, дрилл-даун между видами; **canvas — рендер C4 по умолчанию** (живой), **зоны (`group`)** — рамки внутри scope (subsystem/trust-zone/слой), SVG — для нотаций; [ADR-0020](adr/ADR-0020-structurizr-views.md) · ⚠️ **canvas-рендер C4 и селектор видов удалены в R16.4** (C4 = SVG-граф + Mermaid) |
| **R16** | 2026-12-16 | UI/C4 | [`r16-mermaid-c4`](releases/r16-mermaid-c4/ARCHITECTURE.md) | **✅ завершён (R16.1–R16.2 ✓; R16.3: экспорт `.mmd`/«copy mermaid» ✓, процессы → `sequenceDiagram` ✓)**: C4-диаграммы в нотации **Mermaid** (flowchart + subgraph-зоны, как в доках), один основной рендер (`?renderer=mermaid`), зоны/уровни; **R16.1–R16.2**: 100 % = ширина окна + вертикальный скролл, измеряемое направление (`LR`, fallback `TB`), рёбра только между видимыми элементами (нет узлов с сырыми ключами), зум (−/%/+/fit, Ctrl/⌘+колесо); ревью-фиксы: класс `mermaid-renderer` только для C4 (аспекты — в видимом SVG-канвасе), дрилл System → контейнеры, безопасное удаление проекта (`_safe_name`), единый `C4_PALETTE` (SVG/канвас/Mermaid), перф-фиксы (индексация детей, `Set`, кэш Mermaid, seed по корням), чистка мёртвого кода; **R16.3**: диаграмма следует теме (тёмный фон/заливки/светлый текст в тёмной теме), кэш по теме, перерисовка при переключении; **экспорт `.mmd`/«copy mermaid»** активного C4-вида (копирование в буфер + скачивание файла); **процессы → Mermaid `sequenceDiagram`** (проектор `toMermaidSequence` + рендер в вид «Processes», Mermaid на тёмном фоне); **ограничение набора на уровне** (`#c4-limit`: all/8/12/16/24, топ-N по размеру); **R16.4**: **удалён интерактивный canvas-рендер C4** (`render2d.js`, палитра `#c4-palette`, `window.__c4`/`C4Canvas`, `#canvas2d`, селектор видов `#c4-view` (R15) и лимит `#c4-limit` (A3) — жили только в canvas), C4-рендер по умолчанию — **SVG-граф**, альтернатива — **Mermaid** (переключатель `▦ SVG ↔ Mermaid`, `?renderer=svg|mermaid`, legacy `canvas`→`svg`); навигация по уровням в C4 — через `#lvl-up`/`#lvl-down`/`#level-jump`; [ADR-0021](adr/ADR-0021-mermaid-c4-rendering.md) |
| **R17** | 2026-12-17 | UI/C4 | [`r17-graph-projections`](releases/r17-graph-projections/ARCHITECTURE.md) | **🚧 в работе (R17.1 ✓, R17.2 ✓)**: диаграммы как **проекции графа** (цепочка доверия `код/доки → граф → диаграммы`); **R17.1**: селектор уровня C4 (`#level-jump`) управляет **обоими** C4-рендерами (SVG и Mermaid дают один и тот же «целый уровень»); правка диаграммы — **инструкцией** (`add <Type> <id> [under <parent>]`/`remove <id>`, далее rename/retype/add-edge) → **edit gate** → граф → перепроекция; **R17.2**: дерево «C4 entities» — навигатор по диаграммам (клик по сущности выделяет её на диаграмме; если её нет на текущем виде/уровне — открывается вид/уровень, где она есть; обратная синхронизация выделения; дерево покрывает все корни модели — фикс для крупных графов); **R17.3**: верхняя строка приведена к эталонному составу диаграмм (порядок/имена: C4, Interfaces, Data, States, Processes, Deployment, Access, Quality, Aggregation, Traceability; `crosscutting` → «Traceability» + матрица трассируемости `rTrace`); вкладка аспекта открывается **своей нотацией** по умолчанию (ER/States/BPMN/Tree/Table/Traceability), граф — отдельный режим; **R17.4/R17.5**: инвариант «диаграмма — проекция графа» (каждая нарисованная сущность есть в модели) и «правка человека → граф» (корректная сохраняется через gate, некорректная отклоняется с объяснением, граф не меняется) — зафиксированы тестом «TrustChain»; **R17.6**: грамматика инструкций-правок (`rename <id> to <name>`, `retype <id> to <Type>`, `connect <a> to <b>[ as <type>]` → `update_node`/`add_edge` через gate); **R17.7**: диаграмма Traceability + вкладки аспектов открывают свою нотацию; читаемость крупных моделей — дерево покрывает все корни, крупная нотация ограничивается (`NOTATION_CAP`, пометка «+N more»); [ADR-0022](adr/ADR-0022-graph-projections-and-intent-edits.md) |
| **R18** | 2026-12-20 | Граф/связи | — | **Достоверные связи из стандартных артефактов деплоя** (`backend/relations.py`): env-ссылки ворклоадов на сервисы, `NetworkPolicy`/`CiliumNetworkPolicy`, `Ingress`/`HTTPRoute`/`Gateway`, `docker-compose`; резолвер меток/namespace/имён; **trust-фильтр** убирает выдуманные LLM-связи между сервисами. Сид по k8s-workload'ам (Deployment/StatefulSet → Container; DaemonSet/Job/CronJob → InfraResource; multi-doc; backendRefs), приоритетный сбор манифестов, сохранение seed-пола (alias). [ADR-0023](adr/ADR-0023-relationships-from-deployment-artifacts.md) |
| **R19** | 2026-12-21 | Безопасность/RAG | — | **Безопасность:** `do_PUT` гейтится `_guard` **до** `/api/config` и `/api/projects` (нельзя выключить OIDC/подменить `llm.base_url` без сессии); устранён **IDOR** в `/api/docs`, `/api/rag/search`, `/api/docs/<id>/requirements`, `/api/design`, `/api/models/<id>/edit` — личность берётся из сессии (`self._user`), а не из `?user=`/`body.user`; тесты Ф12.2 под `auth.mode=oidc`. **GraphRAG** (ADR-0024): привязка чанков к узлам графа, гибридный retrieval (сущности → k-hop подграф + чанки), ответ цитирует узлы и чанки; **токенизация** кириллицы и коротких ID (REQ-1). **Docs:** диаграммы развёртывания (K8s farm) и DFD в `PROJECT_OVERVIEW.md`, скриншоты под текущий UI, `entrypoint.sh` пере-применяет env-конфиг, убран дубль `import re`. [ADR-0024](adr/ADR-0024-graphrag.md) |

## Что в каждом каталоге

- **`ARCHITECTURE.md`** — архитектура версии (компоненты, данные, потоки, границы). Есть у всех релизов.
- **`IMPLEMENTATION.md`** — реализация (модули, функции, эндпоинты, хранилище, тесты).
- **`NOTES.md`** — цель/объём/решения (ADR)/свидетельства.
- У R0 — [`STARTING_CONCEPT.md`](releases/r0-prototype/STARTING_CONCEPT.md) (стартовая концепция).
- Ранние релизы (R0…R12) несут все три файла; у R13…R16 — `ARCHITECTURE.md` (детали — в ADR и выше).

## Стартовая идея

[`STARTING_CONCEPT.md`](releases/r0-prototype/STARTING_CONCEPT.md) — исходная концепция (R0).

## Модель и RAG

[`GRAPH_MODEL.md`](GRAPH_MODEL.md) — внерелизное описание графовой модели, её работы
(реконструкция/валидация/синтез) и интеграции с RAG (достоверность данных).

## Концепция и агент

- [`PRODUCT_CONCEPT.md`](PRODUCT_CONCEPT.md) — полная концепция продукта и логика
  реализации по этапам.
- [`RECONSTRUCTION_AGENT.md`](RECONSTRUCTION_AGENT.md) — как работает агент реконструкции:
  промпты, обнаружение/исправление ошибок, коррекция неверных правок человека.
- [`INTERNAL_AGENT_CONCEPT.md`](INTERNAL_AGENT_CONCEPT.md) — концепт нового внутреннего
  агента: ACI-харнесс под граф/реконструкцию/синтез.

## Ближайшие шаги

- **R16 (текущий, C4/UI):** экспорт `.mmd` / «copy mermaid» активного вида; перевод
  процессов на `sequenceDiagram` (в доках MLScan процессы — это Mermaid-sequence).
- **R11 (агент, остаток):** **A4** subagents/параллель (частично), **A5** синтез,
  **A6** доводка, **A7** (permissions/метрики/scripted-тесты).

## Решения

[`adr/`](adr/README.md) — архитектурные решения (ADR-0001…0021), общие для релизов.
