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
  R17 -->   R18["R18 Достоверные связи"]
  R18 --> R19["R19 Безопасность + GraphRAG"]
  R19 --> R20["R20 Входной контекст (G1)"]
  R20 --> R21["R21 Доставка и проверки (G2)"]
  R21 --> R22["R22 Поверхность диаграмм (G3)"]
  R22 --> R23["R23 Визуальный язык диаграмм (V1)"]
  R23 --> R24["R24 Экспорт и share-card (G3 п.33)"]
  R24 --> R25["R25 Story/презентация (G3 п.34)"]
  R25 --> R26["R26 Guide-рекомендатель (G3 п.35)"]
  R26 --> R27["R27 Архитектурная дельта (G3 п.36)"]
  R27 --> R28["R28 MCP-сервер (G4 п.37)"]
  R28 --> R29["R29 Agent Skill / llms.txt (G4 п.38)"]
  R29 --> R30["R30 GitHub Action drift guard (G4 п.39)"]
  R30 --> R31["R31 Property-based тесты ядра (G5 п.40)"]
  R31 --> R32["R32 Бенчмарки реконструкции (G5 п.41)"]
  R32 --> R33["R33 Линт-правила и лимиты (G5 п.42)"]
  R33 --> R34["R34 Качество реконструкции (типы/JSON/salvage)<br/>= текущая версия"]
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
| **R18** | 2026-12-20 | Граф/связи | — | **Достоверные связи из стандартных артефактов деплоя** (`backend/relations.py`): env-ссылки ворклоадов на сервисы, `NetworkPolicy`/`CiliumNetworkPolicy`, `Ingress`/`HTTPRoute`/`Gateway`, `docker-compose`; резолвер меток/namespace/имён; **trust-фильтр** убирает выдуманные LLM-связи между сервисами. Сид по k8s-workload'ам (Deployment/StatefulSet → Container; DaemonSet/Job/CronJob → InfraResource; multi-doc; backendRefs), приоритетный сбор манифестов, сохранение seed-пола (alias). **R18.1**: сигналы доведены до срабатывания на живых репозиториях — Helm/values-рендер перед разбором, `kind` в любой строке манифеста, идентичность сервисов по pod-метке (имя `NetworkPolicy` — не сервис) и направление `ingress`/`egress`, клиенты HTTP в коде как активный сигнал; на целевом `SandAI-Alauda` (Helm) **0 → 170** рёбер, 0 фиктивных, связи совпадают с эталоном. [ADR-0023](adr/ADR-0023-relationships-from-deployment-artifacts.md) |
| **R19** | 2026-12-21 | Безопасность/RAG | — | **Безопасность:** `do_PUT` гейтится `_guard` **до** `/api/config` и `/api/projects` (нельзя выключить OIDC/подменить `llm.base_url` без сессии); устранён **IDOR** в `/api/docs`, `/api/rag/search`, `/api/docs/<id>/requirements`, `/api/design`, `/api/models/<id>/edit` — личность берётся из сессии (`self._user`), а не из `?user=`/`body.user`; тесты Ф12.2 под `auth.mode=oidc`. **GraphRAG** (ADR-0024): привязка чанков к узлам графа, гибридный retrieval (сущности → k-hop подграф + чанки), ответ цитирует узлы и чанки; **токенизация** кириллицы и коротких ID (REQ-1). **Docs:** диаграммы развёртывания (K8s farm) и DFD в `PROJECT_OVERVIEW.md`, скриншоты под текущий UI, `entrypoint.sh` пере-применяет env-конфиг, убран дубль `import re`. **C11:** ревьюер заземлён на **документы проекта** (`docs.corpus` → `review(graph, docs)`): новые замечания `ungrounded_requirement` (требование модели не подтверждено ни одним чанком) и `doc_gap` (задокументированное требование отсутствует в модели — предлагается как `add_node` и закрывается `reconcile`); панель Validation показывает новые виды. **D12:** сводная приёмка «цель ↔ результат» (`backend/acceptance.py`, `POST /api/models/<n>/acceptance`) — graph-diff + конформанс меток + матрица покрытия в одном вердикте (`ok`/`gaps`), сравнение с встроенным графом или сохранённой моделью результата; действие «Acceptance» в панели архитектора. [ADR-0024](adr/ADR-0024-graphrag.md) |
| **R20** | 2026-12-24 | Контекст/безопасность | — | **G1 — входной контекст реконструкции** (идеи Repomix; [ADR-0025](adr/ADR-0025-context-selection-and-secret-safety.md)): **дисциплина выбора файлов** — приоритет игноров (пользовательские паттерны → `.archideignore`/`.ignore`/`.gitignore`/`.git/info/exclude`, глубже — приоритетнее → встроенный список; gitignore-lite матчер `**`/`*`/`?`/якорь), необязательный **отчёт** `ignored[{path,reason}]`/`truncated`; **проверка секретов** — новый модуль `backend/secrets.py` (secretlint-детектор: AWS/приватные ключи/GitHub/OpenAI/Slack/Google/строки подключения к БД/`KEY = value`), файл с совпадением исключается **до** промпта; **«структура — первой»** — `prompt.directory_structure(files)`, блок «## Repository structure» перед файлами. **Токены и бюджет** ([ADR-0026](adr/ADR-0026-context-tokens-and-budget.md)): приближённый токенизатор (`context.approx_tokens`, ≈4 символа/токен), `token_count` и **дерево токенов** (`token_tree` — суммы по каталогам); настройка `context.token_budget` (+ `token_budget_strict`) — `runner._budget_meta` пишет предупреждение при превышении и **падает** при строгом режиме; числа (`tokens`/`token_budget`/`over_budget`) — в `meta.context` (backend-only, UI-поверхности нет). **Git-осознанность** ([ADR-0027](adr/ADR-0027-git-aware-file-priority.md)): `context.recent_files` (локальный `git log -n50 --name-only`, только корень work-tree, без сети) — недавно изменённые файлы получают **приоритет** в `collect_files` (выживают под бюджетом), счётчик — в отчёте и `meta.context`. **Input-процессоры** ([ADR-0028](adr/ADR-0028-input-processors.md)): `backend/processors.py` — «паттерн → команда» (`{match, command, timeout, on_error}`, содержимое на stdin, stdout → контент, без shell, timeout), `on_error ∈ {fail,keep,skip}`, **off по умолчанию** (`context.processors: []`), применяется к коду и докам **до** парсинга; встроенный Helm-рендер R18.1 сохранён. **Доверие к удалённому репо** ([ADR-0029](adr/ADR-0029-remote-repo-trust.md)): `collect_files(..., trust_ignore=False)` не читает игнор-файлы репозитория; `runner._trust_ignore` — локальный путь доверяется, **клон (remote) по умолчанию нет**, opt-in `context.trust_remote_ignore` + опциональный `context.trusted_ignore_sha256` (пин содержимого). Тесты: `G1 …` (API 22 шт: контекст/секреты 10, токены/бюджет 5, git 3, процессоры 2, доверие 2). **Правки по ревью:** секрет-детектор расширен (`-----BEGIN ENCRYPTED PRIVATE KEY-----`/SSH2-ключи, `sk-proj-…`/`sk-svcacct-…`); `report["ignored"]` учитывает встроенные исключения (по одному на каталог) и больше не читает файлы дважды; `doc_gap` дедуплицируется по имени (тест `C11 a documented requirement is a doc_gap once across documents`); `corpus` не перечитывает документы; удалён неиспользуемый `secrets.redact`. |
| **R21** | 2026-12-24 | Доставка/проверки | — | **G2 — доставка и проверки** (идеи Archify; [ADR-0030](adr/ADR-0030-atomic-delivery-and-receipt.md)): **атомарная доставка + receipt** — `model_store.atomic_write` (временный файл в том же каталоге → `fsync` → `os.replace`, очистка temp при сбое) и **sha256-receipt** `<name>.json.sha256`; `save_model` пишет модель и receipt атомарно, `delete_model`/GC чистят receipt; провал записи не портит предыдущую модель («последний хороший»). **Машинночитаемые диагностики** ([ADR-0031](adr/ADR-0031-machine-readable-diagnostics.md)): `backend/diagnostics.py` с единым конвертом `{code, severity, subject, message, evidence, supported_fixes}` и **стабильными кодами правил** (`RULE_CODES`); нормализаторы `from_review`/`from_validation`/`from_diff` + `federate`; **аддитивно** в `review()`/`reconcile()` и `acceptance` (эндпоинт `/validate` не меняется). **Гейты качества раскладки** ([ADR-0032](adr/ADR-0032-layout-quality-gates.md)): `layoutAudit(svg)` в `frontend/app.js` измеряет отрендеренный SVG и рапортует `layout.node_overlap`/`layout.edge_crossing`/`layout.label_edge_overlap`/`layout.text_too_small`; хук `window.__archideLayoutAudit`. Browser-only (визуальная проверка на 3–4 разрешениях отложена). **Layout IR** ([ADR-0033](adr/ADR-0033-layout-ir.md)): layout-хранилище хранит `positions` + **`routes`** (авторские контрольные точки связей, `_clean_routes`, round-trip, неверный формат → 400); SVG-проекция использует авторскую точку вместо авто-изгиба, авто-раскладка — fallback; позиции/маршруты переживают перезагрузку. Тесты: `G2 …` (API 7 шт: atomic 2, diagnostics 3, layout IR 2; браузер 8 шт: layout-гейты 5, layout IR 3). |
| **R22** | 2026-12-24 | Поверхность диаграмм | — | **G3 — продуктовая поверхность диаграмм** (идеи Archify; [ADR-0034](adr/ADR-0034-deep-links.md)): **deep links** — состояние вида во фрагменте URL (`#level=N`, `#focus=ID`, `#reach=ID`, `#route=A~B`), парсится при загрузке и на `hashchange`; **reach** — достижимость по связям (`edges`, оба направления), **route** — кратчайший путь между A и B; `state.deep` ограничивает проекцию и подсвечивает узлы; смена уровня/фокуса **пишет** фрагмент (вид делим). Тесты: `G3 …` (браузер 5 шт). |
| **R23** | 2026-12-27 | Визуализация | — | **V1 — визуальный язык диаграмм** (адаптация стиля [Archify](https://github.com/tt-a1i/archify); [ADR-0035](adr/ADR-0035-diagram-visual-language.md)): **темы** (light/dark) и **пресеты** `classic`/`blueprint`/`sketch` (переключатели + localStorage), единая **kind-палитра** (`C4_PALETTE` — общий базис для SVG и Mermaid; **дефолт обновлён** на современный вид, виден сразу), node-cards со скруглением по пресету и **тенью** (`card-shadow`), рёбра с **open-chevron** наконечником и **label-pill**, поле-сетка/точки по пресету. Тесты: `V1 …` (браузер 7 шт). |
| **R24** | 2026-12-27 | Экспорт | — | **G3 п.33 — экспорт и share-card** (форматы [Archify](https://github.com/tt-a1i/archify); [ADR-0036](adr/ADR-0036-diagram-export-and-share-card.md)): `exportSvgString` (самодостаточный SVG: viewBox по bbox, фон, встроенный стиль), `exportDiagram('svg'|'png'|'webp')` (растр ×2 через canvas) и **share-card 1200×630** (заголовок модели + диаграмма + подпись); кнопки `⤓ svg`/`⤓ png`/`▣ card` + `window.__archideExport`. Тесты: `G3 export …` (браузер 5 шт). |
| **R25** | 2026-12-27 | Презентация | — | **G3 п.34 — Story/презентация** (идеи Archify; [ADR-0037](adr/ADR-0037-story-presentation.md)): **авто-тур** из графа («Overview» → System/Container/External в порядке иерархии), шаг переиспользует проекции (`state.deep` focus + level); панель с подписью, таймлайном-точками, `i / n`, `‹ ›`, `✕`, клавиши ←/→/Esc; `window.__archideStory*`. **Story video 1080p отложено** (недетерминировано в CI). Тесты: `G3 story …` (браузер 5 шт). |
| **R26** | 2026-12-27 | Навигация | — | **G3 п.35 — guide-рекомендатель** ([ADR-0038](adr/ADR-0038-guide-recommender.md)): `backend/guide.py` — детерминированный подбор аспекта по вопросу (ключевые слова/синонимы 10 аспектов) и типа диаграммы; `POST /api/guide {q}`. UI: поле `guide: ask…` + `◎ guide` и команда палитры, открывающая рекомендованный **аспектный вид** (существующий `setView`); `window.__archideGuide`. Тесты: `G3 guide …` (API 3 + браузер 3). |
| **R27** | 2026-12-27 | Дельта | — | **G3 п.36 — архитектурная дельта** (идеи Archify; [ADR-0039](adr/ADR-0039-architecture-delta.md)): `graphdiff.delta(before, after)` — `added/removed/changed/moved` + `edges.added/removed` + `summary` + **receipt** (`before_sha256`/`after_sha256`) + `verdict` (по **id**); `POST /api/delta {before, after}` (или имена моделей); коды `delta_*` + `diagnostics.from_delta`; команда палитры «Architecture delta…» + `window.__archideDelta`. Тесты: `G3 delta …` (API 3 + браузер 3). |
| **R28** | 2026-12-27 | Распространение | — | **G4 п.37 — MCP-сервер** (идеи Repomix `--mcp`; [ADR-0040](adr/ADR-0040-mcp-server.md)): `archide-poc/mcp_server.py` — stdlib MCP поверх **stdio** (JSON-RPC 2.0: `initialize`/`tools/list`/`tools/call`); read-only инструменты `archide.list_models/get_model/validate/review/coverage/guide/delta` поверх ядра (без кода/записи, без сети). Тесты: `G4 mcp …` (API 4 шт). |
| **R29** | 2026-12-27 | Распространение | — | **G4 п.38 — Agent Skill / llms.txt** (стандарты archify/repomix; [ADR-0041](adr/ADR-0041-agent-skill-and-llms.md)): корневой **`llms.txt`** (карта проекта: суть, точки входа MCP/HTTP/UI, ссылки) и **`skills/archide/SKILL.md`** (frontmatter `name`/`description`; когда применять, вызов через MCP `archide.*` и HTTP, примеры, оговорки). Поверхность только из документации. Тесты: `G4 llms.txt …`, `G4 the archide skill …` (API 3 шт). |
| **R30** | 2026-12-27 | Распространение | — | **G4 п.39 — GitHub Action drift-guard** (идеи archify-action/repomix; [ADR-0042](adr/ADR-0042-github-action-drift-guard.md)): `archide-poc/ci_drift.py` — приёмочный `graphdiff.diff` цель↔результат, delta-JSON и **exit 1 при дрейфе** (`--fail-on-drift`); `.github/actions/archide-drift/action.yml` — **composite** action (входы `target`/`result`/`fail-on-drift`/`output`). Без LLM/сети. Тесты: `G4 ci …` (API 3 шт). |
| **R31** | 2026-12-27 | Практики | — | **G5 п.40 — property-based тесты ядра** ([ADR-0043](adr/ADR-0043-property-based-core-tests.md)): детерминированный (seeded, stdlib) генератор случайных графов и инварианты — `normalize` идемпотентна, `model_hash` стабилен при порядке ключей, **срез не добавляет элементов**, **валидация тотальна**. Тесты: `G5 props …` (API 4 шт). |
| **R32** | 2026-12-27 | Практики | — | **G5 п.41 — бенчмарки реконструкции** ([ADR-0044](adr/ADR-0044-reconstruction-benchmarks.md)): `archide-poc/benchmarks.py` — офлайн-CLI (`--cases <dir>` с `reference.json`/`result.json`/`meta.json`): **покрытие узлов**, **edge-fidelity** (precision/recall/F1), **токены/время** из меты, агрегат и JSON-отчёт (бенчмарки не гейтят). Тесты: `G5 bench …` (API 3 шт). |
| **R33** | 2026-12-27 | Практики | — | **G5 п.42 — линт-правила и лимиты** ([ADR-0045](adr/ADR-0045-lint-rules-and-limits.md)): `backend/lint.py` — правила `lint.secret` (общий детектор секретов), `lint.file_too_large`, `lint.file_too_long` + `lint_files`; CLI `archide-poc/lint.py` (exit 1 при находках); коды `lint.*` + `diagnostics.from_lint`. Тесты: `G5 lint …` (API 4 шт). Закрывает раздел G (пп. 21–42). |
| **R34** | 2026-12-29 | Качество реконструкции | — | **Устойчивость реконструкции к слабым моделям** ([ADR-0046](adr/ADR-0046-reconstruction-robustness.md)): **канонизация типов** (регистронезависимо + консервативные синонимы; `metamodel.canonical_*`, канонизация на месте в `validate_graph` и `agent/core`); **толерантный парсинг JSON** (`parse_graph` достаёт наибольший сбалансированный `{…}` из прозы); **salvage аспектного прохода** (`runner._salvage_aspect` — удаляет только невалидные рёбра, сохраняя узлы аспекта); **наведение аспектного промпта** (R36: `prompt.ASPECT_HINTS` «What to look for» + правила «структура — только контекст» / «обязательно добавить узел аспекта»). Ранее опробованный контракт «только новые элементы» (R37) **откатан** — конфликтовал с агентской валидацией; контракт остаётся «полный граф»; **точечный reconciliation** (R38: `aspect_pass.reconcile_subgraph` — bounded-подграф из gap-элементов и их предков вместо всего графа). Тесты: `R34 …`–`R38 …` (API 7 шт). Живые прогоны (corp Qwen4-35B): самореконструкция ArchIDE — валидная модель `ArchIDE.json`, **1873 узла / 1753 ребра, все 10 аспектов**, evidence 1872/1873; **SandAI-Alauda** — **4234 узла / 3769 рёбер** (валид, **evidence 4234/4234**, покрытие требований **9/9**), полнее прежнего v1 (3085/2870). |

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

[`adr/`](adr/README.md) — архитектурные решения (ADR-0001…0046), общие для релизов.
