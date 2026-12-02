# Концепт нового внутреннего агента ArchIDE (harness под граф, реконструкцию и синтез)

Отдельный (внерелизный) документ. Обосновывает и подробно проектирует **нового внутреннего
агента** — «ACI-харнесс», заточенный именно под работу с архитектурным графом,
реконструкцией и синтезом. Опирается на практики Kilo Code, SWE-agent, Aider и RepoGraph.

Связанные: [`GRAPH_MODEL.md`](GRAPH_MODEL.md), [`RECONSTRUCTION_AGENT.md`](RECONSTRUCTION_AGENT.md),
[`PRODUCT_CONCEPT.md`](PRODUCT_CONCEPT.md).

---

## 1. Проблема текущего агента

- **«Затолкать всё в промпт»**: контейнер собирает весь репозиторий и кладёт его в один
  запрос; дальше контекст **обрезается** до бюджета — деталь теряется (ваш кейс).
- **Нет ACI**: у агента нет инструментов *чтения по требованию* и *инкрементальной правки
  графа*; он переэмитит весь граф заново → обрезка/невалидность.
- **Неверный оракул валидации**: агент валидируется слабым зеркалом (401 на `/api/validate`)
  → не сходится к формальным правилам.
- **Дорогая оркестрация**: аспект-проходы — отдельные прогоны (для CLI — отдельные job’ы с
  повторной закачкой репо).

Вывод: нужен **агент с инструментами (ACI), инкрементально правящий граф и валидируемый
формально по ходу.**

## 2. Что берём у практик

| Источник | Практика | Что берём |
|---|---|---|
| **SWE-agent** ([ACI](https://swe-agent.com/latest/background/aci/)) | «Agent-Computer Interface»: качество инструментов и **формата фидбека** важнее «сырого» промпта; lint-gate на правках; viewer по 100 строк; search возвращает только файлы; явное «команда выполнена, вывода нет» | Спроектировать **ACI под граф**: специализированные инструменты + лаконичный структурированный фидбек; **гейт валидации** на каждой правке |
| **Aider** ([repo map](https://aider.chat/docs/repomap.html)) | Компактная карта репо (ключевые символы/сигнатуры), **графовый ранкинг** и отбор самого релевантного под токен-бюджет | `repo_map` с ранкингом + точечные чтения; никакого глобального сжатия |
| **RepoGraph** ([repo](https://github.com/ozyyshr/RepoGraph)) | Repo-level **граф кода** (def/ref), встроенный как **доп. действие** `search_repo <term>` | Инструменты `symbol_def`/`symbol_ref`/`neighbors` над графом кода |
| **Kilo Code** ([custom agents](https://kilocode.ai/docs/customize/custom-modes), [docs](https://kilocode.ai/docs/getting-started)) | Режимы-агенты (code/plan/debug/ask/orchestrator/explore), **permissions** (`read/edit/bash/glob/grep/task`), **subagents**, **skills**, **codebase indexing**, **context condensing**, **memory**, `.kilocodeignore`, лимит **steps** | Режимы-агенты под задачи; permissions (read-only репо); subagents по аспектам; condensing; лимиты шагов/бюджетов |

## 3. Целевая архитектура агента

### 3.1 Режимы-агенты (в духе Kilo modes)

- **plan** — строит план и цели покрытия (без правок графа).
- **explore** — карта репо, поиск, чтение (read-only), сбор «сырья».
- **reconstruct** — из кода: наполняет граф (структура + аспекты).
- **synthesize** — из описания/документов: проектирует полный C4 + аспекты.
- **verify** — считает покрытие/конформность, ищет пробелы, предлагает доборы.
- **repair** — чинит расхождения (неразрушающе, через gate).
- **subagents** — по одному на аспект (`aspect:data`, `aspect:deployment`, …), запускаются
  оркестратором.

Каждый режим — свой системный промпт + **набор разрешённых инструментов** (permissions) и
свой лимит шагов.

### 3.2 ACI: инструменты, заточенные под граф

Три группы. Формат — структурированный (JSON) запрос/ответ; ответ **лаконичен** и
**машиночитаем** (как ACI-фидбек у SWE-agent).

**(a) Repo-инструменты (read-only):**
- `repo_map[budget]` → компактная карта (файлы + ключевые символы/сигнатуры), ранжированная
  по графу зависимостей (Aider-подход) под токен-бюджет.
- `list(path)`; `read(path, start, lines≤100)`; `search(query)` → **только имена файлов**
  (не строки); `symbol_def(name)` / `symbol_ref(name)`; `deps(path)` → импорты/связи.
- `doc_search(query)` / `req_extract(doc)` — для синтеза/требований.

**(b) Graph-инструменты (правки только через gate):**
- `graph_view(aspect?, scope?, depth?)` → срез/аспект текущего графа (детерминированный
  summary, как `graph_summary`).
- `graph_upsert(nodes[], edges[])` → ops `add/update` (НЕ полный дамп графа!).
- `graph_remove(ids[]/edges[])` → с referential actions.
- `graph_attach_evidence(id, files[])`.
- `graph_validate()` → **формальный** валидатор; возвращает список ошибок **по ops**.
- `graph_coverage()` → отсутствующие уровни C4, аспекты, непокрытые требования.
- `graph_diff(target?)` → отклонения/приёмка.

**(c) Мета:**
- `plan(todos)` (todowrite), `ask(question)` (уточнение), `finish(summary)`.

**Ключевые правила ACI:**
1. **Никаких полных переэмитов графа** — только инкрементальные ops. Это устраняет
   обрезку/невалидность «одним куском».
2. **Любая правка — через gate**: `graph_upsert/remove` валидируются немедленно; ошибки
   возвращаются структурированно («узел X: родитель Y недопустим, разрешены …»).
3. **Evidence обязателен** для новых узлов (инструмент отклоняет узел без `evidence`).
4. **Лаконичный фидбек**: успех — одна строка; пусто — явное «ok, без вывода».

### 3.3 Детерминированный пред-слой

До LLM: **tree-sitter/LSP + экстракторы** строят карту репо и **сидят** граф
(модули/классы/импорты, роуты, схемы БД, `Dockerfile`/`compose`, `package.json`/`go.mod`),
проставляя `evidence`. LLM дополняет **семантические аспекты** и связи. Это даёт:
стабильную базу, меньше галлюцинаций, меньше вызовов.

### 3.4 Контекст: ретрив, а не сжатие

- Глобально — `repo_map` под бюджет (графовый ранкинг).
- Детали — точечные `read`/`search`/`symbol_ref` по требованию.
- **Condensing** (Kilo-подход) для длинных сессий + **memory-артефакт** (`graph.json` +
  заметки/`UPSTREAM`-подобный лог), а не «обрезка середины».

### 3.5 Сходимость: покрытие + формальная валидация

Цикл: `plan → explore → reconstruct/synthesize (ops) → validate → coverage → repair`, пока
не выполнены критерии: **граф валиден** И **покрытие полно** (уровни C4 + аспекты +
требования). Оркестратор сам сообщает «не хватает deployment/access/…», и агент дособирает —
вместо слепого `max_repairs`.

### 3.6 Синтез (с нуля)

Тот же harness, но материал — описание + документы: `doc_search`/`req_extract`, режим
`synthesize`, целевое покрытие = полный C4 по уровням + все аспекты; факты — из документов
(evidence = раздел/документ). Формат и gate — те же.

## 4. Протокол цикла

```mermaid
sequenceDiagram
  participant H as Host (оркестратор)
  participant A as Agent (ACI, в песочнице)
  participant R as Repo (read-only checkout)
  participant G as Graph (gate+validator)
  H->>A: цель (реконструкция/синтез, аспект), бюджет
  A->>R: repo_map / read / search / symbol_ref
  R-->>A: лаконичные результаты
  A->>G: graph_upsert(ops) + evidence
  G-->>A: ok | structured errors (по ops)
  A->>G: graph_validate() / graph_coverage()
  G-->>A: errors / gaps
  A->>G: graph_upsert(добор) / graph_remove(repair)
  A-->>H: finish(summary, coverage)
```

Оркестратор на каждом шаге пишет события в ленту; итерации ограничены `steps`/бюджетом.

## 5. Как это ложится на текущий код

- **`agent/sandbox.py`**: заменить `collect()+build_messages` (stuffing) на **tool-loop**
  над скачанным (read-only) репо; `Session` становится циклом «LLM → tool call → результат».
- **Новые инструменты**: файловые (`list/read/search`) — в контейнере; графовые
  (`graph_upsert/remove/validate/coverage`) — вызовы host-эндпоинтов (edit gate и
  `validate` уже существуют). Использовать **session-token** эндпоинты песочницы, чтобы
  работало под OIDC (фикс 401).
- **`runner.py`**: оркестрация = `seed(deterministic) → agent loop → validate → coverage`;
  убрать «job на аспект» для CLI; один контейнер/сессия на прогон.
- **`prompt.py`**: переписать под режимы + **описание ACI** и онтологию (полная метамодель +
  якоря), убрать «верни весь граф».
- **`agents/kilo`**: остаётся опцией (внешний CLI). Builtin превращается в ACI-агента.
- **Edit gate/`constraints`/`review`** — переиспользуются как оракул и как «repair».
- **Тесты**: детерминированный **scripted tool-agent** (фикстуры ответов инструментов) для
  e2e; реальный LLM — в live-прогонах. Тесты-до-реализации, e2e-гейт (AGENTS.md).

## 6. Бюджеты, безопасность, наблюдаемость

- **Permissions**: репо read-only; правки графа — только через gate; bash — запрещён или
  ограничен (для synthesize/reconstruct он не нужен).
- **Лимиты**: `steps` на агента, токен-бюджет на `repo_map`, общий бюджет вызовов/времени.
- **Метрики**: число вызовов, суммарные токены in/out, время по фазам, coverage деltas,
  доля ops, отклонённых gate.
- **Безопасность**: без bind-mount (ADR-0005), ключ LLM вне контейнера (ADR-0006), sandbox
  token для graph/validate.

## 7. Метрики успеха

- **Сходимость**: доля прогонов с валидным графом и полным покрытием (цель ≫ текущей).
- **Скорость**: вызовов/токенов/времени на прогон (цель — кратно меньше).
- **Точность**: доля узлов с `evidence`, число отклонений код↔доки, приёмка `ok`.

## 8. План внедрения (инкременты, тесты-first)

1. **ACI-каркас**: инструменты `list/read/search/repo_map` + `graph_view/upsert/validate`;
   переход на ops вместо дампа; **единый формальный валидатор** (фикс 401).
2. **Deterministic seed**: tree-sitter/LSP-карта + экстракторы → сид графа.
3. **Coverage-loop**: `graph_coverage` → доборы; критерии сходимости.
4. **Subagents по аспектам** и параллель; condensing/memory.
5. **Synthesize-режим** на том же harness.
6. Доводка: permissions/лимиты, метрики, scripted-агент для e2e.

## 9. Риски и открытые вопросы

- Детерминизм агентных прогонов в тестах (решается scripted tool-agent + mock LLM).
- Качество tree-sitter/LSP покрытия языков (нужен набор парсеров; fallback — regex).
- Стоимость многошаговых прогонов (ограничивается бюджетом `steps`/токенов).
- Совместимость с внешними CLI-агентами (Kilo) — держать как отдельный адаптер.

## 10. Источники

- SWE-agent — Agent-Computer Interface: <https://swe-agent.com/latest/background/aci/>
- Aider — Repository map: <https://aider.chat/docs/repomap.html>
- RepoGraph — repository-level code graph: <https://github.com/ozyyshr/RepoGraph>
- Kilo Code — docs и custom agents: <https://kilocode.ai/docs/getting-started>,
  <https://kilocode.ai/docs/customize/custom-modes>
