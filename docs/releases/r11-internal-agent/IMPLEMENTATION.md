# R11 · Реализация (внутренний агент / ACI-харнесс)

> Связанные: [`ARCHITECTURE.md`](ARCHITECTURE.md), [`NOTES.md`](NOTES.md),
> [`../../INTERNAL_AGENT_CONCEPT.md`](../../INTERNAL_AGENT_CONCEPT.md).

## 1. Что меняется в коде

- **`agent/sandbox.py`**: вместо `collect()` всех файлов + `build_messages` (stuffing) —
  **tool-loop** над скачанным (read-only) репозиторием. Один контейнер/сессия на прогон.
- **`agent/core.py`**: `Session` → цикл «LLM → tool-call → результат»; парсинг ответов,
  вызов инструментов, бюджет `steps`/токенов. `validate_graph`-зеркало остаётся только как
  страховка. *(A1.3: read-only tools `list/read/search` + луп реализованы.)*
- **Новые repo-инструменты** (в контейнере): `list`, `read(start,lines≤100)`, `search`
  (только файлы), `repo_map` (tree-sitter/LSP + ранкинг), `symbol_def`/`symbol_ref`, `deps`;
  для синтеза — `doc_search`, `req_extract`.
- **Graph-инструменты** (host-эндпоинты, stateless, как `/api/validate`): `/api/graph/apply`
  (ops → граф через edit gate, возвращает валидацию/нарушения), `/api/graph/coverage`
  (уровни C4 + аспекты + per-aspect метрики), `/api/graph/view` (срез по scope или аспекту).
  Позже — session-токен-эндпоинты поверх тех же функций.
- **`backend/runner.py`**: оркестрация = `seed(deterministic) → agent-loop → validate →
  coverage`; убрать «job на аспект» для CLI; заменить примитивный репайр на coverage-цикл.
- **`backend/prompt.py`**: промпты **режимов** + **описание ACI** и полная онтология
  (метамодель + якоря); убрать требование «верни весь граф».
- **Новый внутренний эндпоинт** формальной валидации для песочницы (token-based) — чтобы
  агент валидировался тем же валидатором, что и хост (фикс 401).
- **Детерминированный пред-слой**: `backend/seed.py` (`seed_structure`) — C4-скелет
  **System → Container → Component → Module** из файлов репо (манифесты/каталоги/расширения),
  с `evidence`; доступен как stateless ACI-инструмент `POST /api/seed`. Подключение внутрь
  builtin-loop — A1.3/A3.

## 2. Тесты

- **Scripted tool-agent** (детерминированные ответы инструментов на фикстурах) для e2e:
  прогон «seed → ops → validate → coverage» без LLM.
- API: gate/ops, coverage, единый валидатор (в т.ч. доступ по session-token).
- Браузер: лента событий агентного прогона, проблемы/покрытие.
- Тесты пишутся **до** реализации; после — `bash tests/run_e2e.sh`.

## 3. Этапы (по инкрементам, каждый с тестами и зелёным e2e)

- **A1** ACI-каркас: repo-инструменты (`list/read/search/repo_map`) + `graph_view/upsert/validate`;
  переход на ops; **единый валидатор** (фикс 401).- **A2** Детерминированный сид графа (tree-sitter/LSP + экстракторы, evidence).
- **A3** Coverage-loop: `graph_coverage` → доборы; критерии сходимости. *(ядро — сделано:
  `merge.next_steps`)*
- **A4** Subagents по аспектам + параллель; condensing/memory.
- **A5** Режим `synthesize` на том же harness (документы/требования).
- **A6** Доводка: permissions/лимиты, метрики (вызовы/токены/время/coverage), scripted-агент.

## 4. Метрики приёмки

- Доля прогонов с **валидным графом и полным покрытием** — существенно выше текущей.
- **Вызовы/токены/время** на прогон — кратно меньше.
- Доля узлов с `evidence`; число отклонений код↔доки.

## 5. Совместимость и риски

- `agents/kilo` (CLI) сохраняется; builtin становится ACI-агентом.
- Риски: детерминизм агентных тестов (scripted), покрытие языков парсерами (fallback),
  стоимость многошаговых прогонов (бюджет `steps`).

## 6. Артефакты

- Концепт: [`../../INTERNAL_AGENT_CONCEPT.md`](../../INTERNAL_AGENT_CONCEPT.md).
- Решение: [ADR-0016](../../adr/ADR-0016-agentic-aci-harness.md).
- Статус: **в работе** (A1.1 сделано; A1.2…A6 — далее).

## 7. Прогресс

- **A1.1 — сделано:** stateless `/api/validate` доступен агенту без OIDC-сессии
  (`server.py` `_guard`), т.е. агент валидируется **единым формальным валидатором** — причина
  «formal validator unreachable (401) → weaker local validator» устранена. Покрытие:
  `tests/api/test_api.py` (`R11/A1 stateless /api/validate доступен агенту без сессии`).
- **A-Convergence (prompt edge rules) — сделано:** в промпты (base/aspect/design) добавлены
  **правила конечных точек рёбер** (`EDGE_RULES`: `reads/writes`, `exposes`, `flows_to`,
  `emits`, `aggregates`, `allowed`, `governs`, …) — модель сразу выдаёт валидные связи,
  меньше ошибок и репэйров. Покрытие: `R11 edge endpoint rules are in the prompt`.
- **A7 (retrieval-first) — сделано (opt-in `context.agent_retrieval`):** базовое сообщение
  несёт **карту репо** (`build_repo_map`: файл → символы) и инструкцию пользоваться
  инструментами, вместо всего исходника; агент читает нужное по требованию. Покрытие:
  `R11/A7 retrieval-first sends a repo map, not the full source`. (Смена дефолта — после
  стабилизации на реальных прогонах.)
- **A1.4 — сделано:** repo-инструменты агента (dependency-free, поверх собранных файлов):
  `repo_map` (карта символов по языкам), `symbol_def`/`symbol_ref`, `deps` (импорты) — агент
  видит структуру и читает нужное, а не «весь репозиторий». Покрытие:
  `R11/A1.4 repo_map gives the agent a symbol map`.
- **A1.2 — сделано:** stateless ACI-инструменты графа — `POST /api/graph/apply`
  (инкрементальные ops через gate; возвращает граф + `validation` + `violations`),
  `POST /api/graph/coverage`, `POST /api/graph/view`; доступны агенту без OIDC-сессии.
  Покрытие: `R11/A1 graph/apply …`, `graph/coverage …`, `graph/view …` (API-тесты).
- **A2.3 — сделано:** сид аспектов на парсерах: из HTTP-роутов строятся узлы
  **Interface/Operation** и ребро **`exposes`** (Component→Interface) с `evidence`.
  Покрытие: `R11/A2 seed derives interfaces/operations from routes`.
- **A2 — сделано (tool):** детерминированный сид структуры `backend/seed.py` +
  stateless `POST /api/seed` (C4-скелет с `evidence`, валиден; из импортов строятся
  `depends_on`-рёбра — A2.2). Покрытие:
  `R11/A2 seed builds a C4 skeleton with evidence`, `R11/A2 seed derives depends_on edges from imports`,
  `R11/A2 seed rejects missing files (400)`.
- **A3 (ядро) — сделано:** детерминированный план покрытия `merge.next_steps(graph)`
  (что дособрать: аспекты/уровни), отдаётся в `POST /api/graph/coverage` (`next_steps`).
  Покрытие: `R11/A3 graph/coverage plans the next steps (deterministic)`.
- **A3.3 — сделано:** **coverage-loop** в раннере (opt-in `context.coverage_loop`): по
  `merge.coverage_targets(graph, attempted, limit)` дособираются отсутствующие аспекты
  (в пределах `coverage_rounds`); событие `coverage loop: …`. Покрытие:
  `R11/A3 coverage loop targets the missing aspects`.
- **A1.3 / A3.2 — сделано (в раннере):** `reconstruct` строит детерминированный сид из
  репозитория и использует его как «пол» (если base-проход вернул пусто); по завершении
  эмитятся события `seed: …` и `next steps: …` (план покрытия). Покрытие:
  `S2 the run emits a structural seed of the repository`, `S2 the run plans the next coverage steps`.
- **A1.3 (tool-loop) — сделано:** `agent.core.Session.ask` исполняет **tool-call** модели
  (read-only `list/read/search` + инкрементальные правки `graph_apply` через gate;
  бюджет `max_tool_steps`) и продолжает беседу; при ответе графом — прежний цикл
  валидации/репэйра. Для песочницы прокинуты `ARCHIDE_VALIDATE_URL`/`ARCHIDE_GRAPH_URL`.
  Покрытие (детерминированные unit-тесты): `R11/A1.3 the agent executes a tool call and then the graph`,
  `R11/A1.3 the agent applies graph ops through the gate`.
  e2e: API 262/262, browser 252/252.
- **A6 (срез) — сделано:** агент эмитит метрики прогона — событие
  `metrics: llm_calls=… tool_steps=… nodes=… edges=…`. Покрытие:
  `S2 the run emits metrics (calls/steps/nodes)`.
- **A5 (срез) — сделано:** инструмент `req_extract` (строки-требования из документов для
  синтеза) в tool-loop. Покрытие: `R11/A5 the agent can extract requirements from documents`.
- **A4 (срез) — сделано:** e2e-проверка tool-loop в реальном прогоне (local runner +
  stub-LLM: tool-call `list` → граф). Покрытие:
  `R11/A4 the agent tool loop runs end-to-end in a real run`.
- **A6 (permissions) — сделано:** `llm.allowed_tools` ограничивает набор инструментов;
  вызов вне набора отклоняется (событие `denied by policy` + ошибка модели). Покрытие:
  `R11/A6 the agent refuses a tool outside the permission set`.
- **A6 (бюджет) — сделано:** `llm.max_llm_calls` останавливает «разбежавшийся» цикл с
  понятной ошибкой. Покрытие: `R11/A6 the agent enforces an LLM call budget`.
- **A6.2 (токен-бюджет) — сделано:** приблизительный расход токенов (chars/4), лимит
  `llm.max_tokens_budget`; событие метрик теперь `metrics: … tokens≈N …`. Покрытие:
  `R11/A6 the agent enforces a token budget`.
- **A4 (режимы) — сделано:** режим агента (`options.mode`) выбирает набор инструментов
  (`runner.mode_tools`: `explore` → read-only+req_extract; `verify` → read-only;
  иначе — все); раннер эмитит `agent mode: …`. Покрытие:
  `R11/A4 agent modes restrict the tool set`, `S2 the run reports the agent mode`.
- **A4.2 (память/режимы) — сделано:** режим **`plan`** (read-only, без правок графа);
  при усечении сессии (`_fit`) сохраняется **маркер «condensed-memory»** о числе
  отброшенных ходов. Покрытие: `R11/A4 plan mode is read-only`,
  `R11/A4 trimming keeps a condensed-memory marker`.
- **A5+ (design через harness) — сделано:** design-прогон (описание/документы) использует
  tool-loop (`req_extract`) — e2e с docs-only репозиторием и stub-LLM. Покрытие:
  `R11/A5 a design run uses the tool harness`.
- **A6.3 (метрики в meta) — сделано:** `reconstruct` кладёт в `meta` — `coverage`,
  `coverage_next_steps`, `metrics` (строка метрик агента) — доступно UI/Report из записи прогона.
  Покрытие: `R11/A6 the run meta carries coverage and agent metrics`.
- **A6 (scripted provider) — сделано:** режим `llm.mode="script"` — детерминированные
  ответы из `llm.script` (без сервера) для тестов и воспроизводимых агентных прогонов.
  Покрытие: `R11/A6 the scripted provider returns scripted replies in order`.
- **A3.2+ (поверхность плана) — сделано:** `POST /api/models/<n>/coverage-matrix` теперь
  отдаёт `next_steps` (план покрытия) — доступно UI/Report. Покрытие:
  `R11/A3 coverage-matrix surfaces the coverage plan`.
- **A6+ (UI) — сделано:** tool-события агента подсвечиваются в ленте Activity
  (`#activity .ev.tool`); `window.appendEvents` — детерминированный тест-хук. Покрытие:
  `R11/A6 tool events are marked in the activity log`.
- **A4++ (движок параллельных subagents) — сделано:** `backend/parallel.py`
  (`run_aspects_parallel`) — аспектные subagents параллельно, **серийный merge через gate**
  (enforce+validate+rollback), порядок детерминирован; `run_one`/`merge` инъектируются.
  Покрытие: `R11/A4 parallel aspect subagents merge validated aspects in order`.
- **A4++-wiring — сделано (opt-in):**
  `runner._run_aspect_passes` при `context.aspect_parallel`
  и local-runner запускает аспектные subagents параллельно (свежая сессия на аспект);
  по умолчанию — прежний последовательный путь. Флаг выведен в **Setup** и round-trip’ится
  через `/api/config`. Покрытие: `R11/A4 aspect_parallel is configurable (round-trip)`.
- **Сходимость (sanitize + quick-fix) — сделано:** `graph_schema.sanitize_graph` удаляет
  невалидные кросс-аспектные рёбра при сохранении (модель остаётся валидной и правимой);
  `Problems → Fix` теперь чинит и ошибки валидации (`edge SRC->DST: …` → удаление ребра).
  Покрытие: `R11 sanitize drops invalid cross-aspect edges`.
  e2e: API 277/277, browser 256/256.