# ArchIDE — план доработок (roadmap)

Приоритезированный план. Статус: ✅ готово · 🚧 в работе · ⏳ запланировано.
Сквозное правило (см. [`../AGENTS.md`](../AGENTS.md)): **тесты до реализации → `bash tests/run_e2e.sh` PASS →
`docs/RELEASES.md` (+ADR) → при UI — скриншот в `docs/screenshots/` и README**.

Текущее: R0–R34 (R18.1, C11, D12, G1: 21–27 ✅, G2: 28–31 ✅, G3: 32–36 ✅, G4: 37–39 ✅, G5: 40–42 ✅, V1 ✅, R34 — качество реконструкции ✅); e2e **API 404/404, браузер 347/347** (R16.4: canvas-рендер C4 удалён, C4 = SVG + Mermaid;
R17.1–R17.3: C4-уровень для обоих рендеров + правки инструкцией, дерево-навигатор, эталонный состав
диаграмм; R17.4/R17.5: инварианты «диаграмма — проекция графа» и «правка → граф»; R17.6: грамматика
правок rename/retype/connect); MLScan — 3163 узла / 24 контейнера; две версии деплоя.
Планы — разделы **F** (R17: диаграммы-проекции графа) и **G** (опыт сторонних проектов: Archify, Repomix).

---

## A. C4 / UI (остаток R16)

1. ✅ **Экспорт `.mmd` / «copy mermaid»** активного C4-вида — кнопка `⧉ mermaid`: копирует исходник в
   буфер и скачивает `<view>.mmd` (добавлено в R16.3, тесты `runMermaidExport`).
2. ✅ **Процессы → `sequenceDiagram`** — процесс рендерится Mermaid-`sequenceDiagram` в виде «Processes»
   (проектор `toMermaidSequence`, участники = концы связей, сообщения = call/flow-рёбра, фильтр from/to) — R16.3.
3. ✅ **Ограничение набора на уровне** — контрол `#c4-limit` (all/8/12/16/24) каппит элементы
   уровня топ-N по размеру (число детей, затем имя), сохраняя scope-рамку и внешние — R16.3.
4. ⛔ **R12-канвас:** снято — интерактивный canvas-рендер C4 удалён в **R16.4** (render2d.js и его
   popover-палитра); добавление узла остаётся в SVG-виде (popover по клику на пустом канвасе).

## B. Внутренний агент (остаток R11)

5. ⏳ **A4:** subagents/параллель по аспектам — довести `aspect_parallel` до прод-качества.
6. ⏳ **A5:** синтез «с нуля» по описанию/требованиям в тот же граф с валидацией.
7. ⏳ **A6:** доводка — сходимость, бюджет контекста, repair-loop.
8. ⏳ **A7:** permissions/метрики/scripted-тесты ACI-харнесса; детерминированные прогоны.

## C. Реконструкция и качество модели

9. 🚧 **Реальный LLM-прогон (live, не `mock`)** — путь проверен на локальной **Ollama** (`qwen3-coder`):
   небольшой репозиторий даёт валидный реальный граф (`demo_repo` → 31 узел / 22 ребра). **Полный MLScan
   локальной моделью не выходит**: граф получается неполным (10 узлов) и с галлюцинациями путей — нужен
   более сильный LLM (корп. инференс по токену) или доработка промпта/сида. `mode=mock` остаётся
   детерминированным для тестов.
   - ✅ **Проверено на корп. эндпоинте** (настройки ArchIDE: `http://192.168.20.20:8000/v1`,
     `unsloth/Qwen4-35B-A3B-GGUF`, `mode=live`, `runner=local`): `sample_repo` → **валидный
     многоаспектный граф 26 узлов / 30 рёбер**, у **всех** узлов есть `evidence`, ошибок валидатора нет.
   - ✅ **Реальный масштаб**: `archide-poc/backend` → **валидный граф 942 узла / 985 рёбер**,
     **100% evidence** (942/942), 0 ошибок и 0 предупреждений валидатора, ~9 мин; аспекты покрыты
     (Operation/Interface/Data/States/Process/NFR/…). Следующее: MLScan/целевой репозиторий и
     сравнение полноты.
   - ✅ **Целевой масштаб на сильной модели (R34–R36, corp `Qwen4-35B`):** **самореконструкция ArchIDE**
     → **1873 узла / 1753 ребра, все 10 аспектов**, evidence 1872/1873; **SandAI-Alauda** → **4234 / 3769**
     (валид: 0 ошибок/предупреждений, **evidence 4234/4234**, покрытие требований **9/9**), что **полнее
     прежнего v1** (3085/2870) за счёт ранее пустых аспектов (aggregation/crosscutting/access: `AggregationInterface`
     75, `Requirement` 9, `Capability` 5, `Decision` 6). Остаток — гранулярность (`Operation` ≈1704) и шум
     контейнеров. Ранее на слабой модели аспекты давали `+0`; устранено канонизацией типов, толерантным
     JSON и salvage аспектов (ADR-0046).
   - ✅ **Целевой репозиторий `pol4/SandAI-Alauda`** (AISandBox MVP4; 2115 файлов, Python/TS/YAML):
     live-реконструкция → **валидный граф 3085 узлов / 2870 рёбер**, **100% evidence**, 0 ошибок/предупреждений
     (~20 мин). Аспекты: interface (1733 Operation + 202 Interface + 36 Message), data (140 DataEntity +
     79 Attribute + 31 DataStore + 31 SchemaRef), behavior (124 State + 126 Transition + 116 Event +
     28 StateMachine), quality (212 Constraint + 29 NFR + 23 SLO), access (23 Policy). UI держит нагрузку:
     C4 7 контейнеров → 27 компонентов, дерево 600 пунктов, крупные нотации ограничены (C10).
     **Наблюдение:** структурный каркас тонкий (1 System / 7 Container / 27 Component) при богатых
     аспектах; в репозитории — эталон `Arch/ARCH_Overview.md` (~19 сервисов) и `deploy/` (53 k8s-workload'а),
     а сид смотрел только build-манифесты.
     - ✅ **Фикс сида:** сид теперь выводит контейнеры и из **Kubernetes-workload'ов** (Deployment/StatefulSet/
       DaemonSet/Job/CronJob, evidence = манифест; дедуп по имени). Тест `R11/A2 seed derives containers
       from Kubernetes workloads`.
     - ✅ **Фикс merge (`_merge_seed_floor`):** контейнеры детерминированного сида больше не теряются —
       после базового прохода недостающие контейнеры сида догибаются в граф (дедуп по имени, под System
       графа). Тест `R11/A2.4 the deterministic seed floor is kept through the base pass`. Заодно: для
       reasoning-моделей `max_tokens` оставлять незаданным (0) — иначе `empty LLM response`.
     - ✅ **Эффект (перепрогон v3, `SandAI-Alauda`):** C4-каркас **7 → 46 контейнеров** — появились
       реальные сервисы (Hermes runtime, agent-broker, guardrails, workspace, llm-guard/dns-guard,
       devorch, scanner-staging, tetragon, …); граф **3305 узлов / 3037 рёбер**, 100% evidence, 0 ошибок
       (v1/v2 были 3085/2870). Прочее: Helm-шаблоны `name: {{…}}` больше не дают контейнеров;
       дубли имён (описательное «Agent broker service» + k8s «agent-broker») сведены дедупом по
       нормализованным токенам имени (`_name_tokens`).
     - ✅ **Сверка с эталоном** `Arch/ARCH_Overview.md` (§4.1, 19 сервисов), перепрогон v4 (дедуп):
       **3258 узлов / 3005 рёбер**, **33 контейнера** (7 → 46 → 33), 100% evidence, 0 ошибок.
       Покрытие **16/19**: 12 — как C4-контейнеры (SPA/DevOrch/Workspace/Scanner/LLM-Guard/DNS-Guard/
       tetragon/Kata-песочница/code-server/clickhouse/Vault/Keycloak), 4 — как узлы других типов
       (Redis и PostgreSQL → `DataStore`, Observability → `InfraResource`, Unified API → `Interface`);
       **не найдены 3**: SPA/BFF `rngpt-frontend/backend`, `admin-ui`, `av-fetch (CronJob)`.
       Замечания: в контейнеры попадали k8s-сайдкары/jobs.
     - ✅ **A — сайдкары/джобы в отдельное представление:** в C4 идут только **Deployment/StatefulSet**
       (сервисы), а **DaemonSet/Job/CronJob** → узлы **`InfraResource`** (deployment-аспект, под
       System), т.е. в «Deployment», а не в C4. Тест `R11/A2 seed sends Kubernetes sidecars/batch to
       InfraResource, not C4`.
     - ✅ **B — дотянуть пропуски:** причина была в байтовом лимите `collect_files` (4 МБ), обрезавшем
       файлы до `src/`. Теперь **структурные манифесты (build + k8s-workload yaml) собираются первыми**,
       не отсекаясь лимитом — `rngpt-frontend/backend` (Deployment под `src/rn-gpt`) попадают в граф.
       Тест `R11/A2.4 collect_files keeps structural manifests past the byte cap`.
     - ✅ **Маршрутные сервисы — из Gateway/HTTPRoute `backendRefs`:** `admin-ui` в репозитории только
       как ссылка (Gateway backendRef + ConfigMap + код), без workload — теперь такие `backendRefs`
       (inline и блок) дают C4-контейнеры. Тест `R11/A2 seed derives route-facing services from Gateway
       backendRefs`.
     - ✅ **Итог сверки (перепрогон v8):** **3129 узлов / 2884 рёбра**, 100% evidence; покрытие эталона
       `Arch/ARCH_Overview.md` — **19/19, пропусков нет**. C4 — 68 контейнеров, sidecars/batch — **27
       узлов `InfraResource`** в представлении Deployment. Все находки (`rngpt-*`, `av-fetch`,
       `admin-ui`) закрыты фиксами multi-doc, backendRefs, сохранения `InfraResource` и приоритетного
       сбора манифестов.
     - ⚠️ **Связи (C11) — исправление.** Обнаружено: межсервисные связи в C4 были **выдуманы**
       (LLM/импорты кода) и не совпадали с эталоном. **Источник истины — матрица сети
       `deploy/netmatrix.yaml`** (151 правило, сгенерировано из живых NetworkPolicy). Фикс: сид выводит
       `depends_on` из строк с **обоими** pod-эндпоинтами (`from_pod`+`to_pod`); `collect_files` держит
       `netmatrix.yaml` вне лимита; `_merge_seed_floor` сохраняет seed-рёбра и **перенаправляет (alias)**
       отброшенные при дедупе узлы на их эквиваленты в графе. Итог v10 (**3145 узлов / 2866 рёбер**):
       реальные связи появились — `devenv-api→devorch`, `devorch→llm-guard`, `devorch→workspace-svc`,
       `llm-guard→otel-collector`, `dns-guard→otel-collector` (совпадают с эталоном).
     - ✅ **Общий подход (ADR-0023, R18).** Привязка к частному `netmatrix.yaml` убрана. Связи
       реконструируются из **стандартных артефактов** (`backend/relations.py`): env-ссылки ворклоадов на
       сервисы, `NetworkPolicy`/`CiliumNetworkPolicy`, `Ingress`/`HTTPRoute`/`Gateway`, `docker-compose`;
       резолвер отображает метки/ns/имена в идентичность сервиса, каждое ребро — с evidence. **Trust-фильтр**
       (merge + финальный проход) **убирает выдуманные рёбра** между сервисами, не подтверждённые
       артефактами. Итог v13 (**3066 узлов / 2847 рёбер**): межсервисных выдуманных связей — **0**.
        **Ограничение (снято в R18.1):** у Helm-шаблонизированных репозиториев литеральные значения
        были скрыты за `{{ }}` → общий извлекатель давал мало рёбер. ✅ **R18.1** закрыл «Следующее»:
        (а) best-effort **рендер Helm/values** перед разбором (`{{ .Values.* }}`/`{{ .Release.* }}`/
        `{{ .Chart.* }}` + `default`); (б) **клиенты HTTP в коде** — активный подтверждающий сигнал;
        (в) **ns-уровневые потоки** через карту ns→сервис. Заодно исправлено: `kind` теперь ищется
        в любой строке манифеста (`re.M`; раньше реальные манифесты с комментариями/`apiVersion`
        пропускались целиком), идентичность сервисов — по pod-метке (`app`), а не по имени объекта
        `NetworkPolicy`, направление ребра — по секции `ingress`/`egress`. Замер на `SandAI-Alauda`
        (Helm): **0 → 170** рёбер (env 49, netpol 39, netpol-ns 57, http 13, http-env 12), 0 фиктивных;
        связи совпадают с эталоном. Тесты: `R18.1 relations …` (9 шт).
10. 🚧 **Многоуровневость и читаемость крупных диаграмм.** `group`/уровни для MLScan, чтобы L3 не был
    «кашей».
    - ✅ **Ограничение крупной нотации** (`renderNotationInto`, `NOTATION_CAP=60`): аспект с сотнями
      элементов рисуется ограниченным набором (детерминированно, по имени) + пометка «+N more — select
      an element in the tree to scope», вместо сжатия «в кашу». На реальном графе (`backend`): вкладка
      Interfaces 758 → 17 подписей, Quality 402 → 184. Тест `runBigAspectBound`.
    - ✅ **Дерево сущностей**: структурный каркас (System/Container/Component/Module/Actor/External)
      идёт первым среди детей — на реальной модели к System привязаны сотни аспектных узлов (MLScan:
      201 узел на глубине 1), и раньше каркас тонул в них. Тест `runTreeOrder`.
11. ✅ **RAG-заземление + review/reconcile в UI** — ревьюер сверяет модель с **документами
    проекта** (`docs.corpus` → `review(graph, docs)`): замечания `ungrounded_requirement`
    (требование модели не подтверждено документами) и `doc_gap` (задокументированное
    требование отсутствует в модели; предлагается как `add_node`, `reconcile` закрывает
    разрыв), панель Validation показывает новые виды. Без документов ревью остаётся
    чисто внутренним. Тесты: `C11 …` (API 5 шт + браузерный 1).

## D. Кодогенерация и приёмка (Ф5)

12. ✅ Генерация артефактов из модели, **метки трассируемости**, конформанс и **graph-diff**-приёмка
    «цель ↔ результат». Сводный приёмочный поток — `backend/acceptance.py` +
    `POST /api/models/<n>/acceptance`: **graph-diff** (`graphdiff`) + **конформанс меток**
    (`generate.conformance`) + **матрица покрытия** в одном вердикте (`ok`/`gaps`); сравнение
    с встроенным графом (`result`) или сохранённой моделью (`result_model`), `scope` —
    ограничение среза. UI: действие «Acceptance» в панели архитектора. Тесты: `D12 …`
    (API 5 шт + браузерный 1).

## E. Деплой и эксплуатация

13. ⏳ **Корпоративный тенант (Ф12):** `deploy/tenant/` (манифесты/values), онбординг
    (Harbor/Vault/Keycloak/AppProject), `smoke`.
14. ⏳ Наблюдаемость в проде: метрики/трейсы/логи, алерты.

---

## F. R17 — диаграммы как проекции графа (план)

**Инвариант (цепочка доверия):** `код/документация → граф (evidence + RAG-заземление) → диаграммы`.
Ни один рендер не читает исходники/документы напрямую — только модель (`state.graph`, загруженная по API).

15. ✅ **R17.1 — редактируемая C4-диаграмма, следующая выбранному уровню (правки — инструкцией/агентом).**
   (реализовано: селектор уровня управляет обоими C4-рендерами; `add`/`remove` через gate → граф →
   перепроекция; тесты `runC4LevelView`; [ADR-0022](adr/ADR-0022-graph-projections-and-intent-edits.md))
   - Один набор элементов для **обоих** C4-рендеров (Mermaid и SVG): селектор уровня над экраном
     (`#level-jump`, `#lvl-up`, `#lvl-down`) → `computeView()`. Сейчас Mermaid его игнорирует
     (`renderC4Mermaid` берёт `activeView/defaultView`) — унифицировать.
   - **Модель редактирования — intent-first (инструкция/агент), а не in-place правка диаграммы.**
     Выделение на диаграмме/в дереве задаёт **субъект** правки; изменение вводится **инструкцией**:
     детерминированная грамматика команд для частых операций (rename/retype/add-node/add-edge/remove,
     с referential actions) и **агент** — для нечётких/многошаговых. Всё — через **edit gate**
     (`POST /api/models/<name>/edit`, validate + `auto_repair`) → граф → перепроекция в Mermaid/SVG.
     Уже есть: `parseIntent` (`add`/`remove`/`apply`), `applyEdit`, панель агента применяет ответ как
     транзакцию (UI-4), чат-интенты (Ф4.7); undo/redo транзакций.
   - **Две цели правки:** «граф» — основной, быстрый, валидируемый путь; «код» — отдельный тяжёлый путь
     (агент правит репозиторий в песочнице → реконструкция/`merge` → граф), когда изменение должно
     попасть в исходники. Диаграмма/дерево — вид + поверхность выбора; Mermaid остаётся чистой
     проекцией. **ADR-0022.**

16. ✅ **R17.2 — дерево «C4 entities» как навигатор по диаграммам.**
   (реализовано: клик по сущности в дереве выделяет её на диаграмме (`rect.sel-node`); если её нет
   на текущем виде/уровне — открывается вид/уровень, где она есть (`navigateToNode`); обратная
   синхронизация — `syncTreeSelection()` в `render()`; дерево покрывает **все** корни модели
   (System + внешние), а не только первый — фикс для крупных моделей (на реальном графе 942 узла
   дерево даёт 358 пунктов); тесты `runC4TreeNav`/`runTreeMultiRoot`)
   - Дерево (`buildTree`, `#tree-body`) показывает **сущности, присутствующие на диаграммах**
     активного вида/уровня (а не весь граф).
   - Клик по сущности → **подсветка** на диаграмме; если её нет в текущем виде/уровне — автоматически
     открыть вид/уровень, где она есть (смена `state.view`/уровня + подсветка + scroll into view).
   - Обратная синхронизация: выделение на диаграмме подсвечивает узел дерева.

17. ✅ **R17.3 — верхняя строка = эталонный состав диаграмм (из доков + MLScan).**
   (реализовано: `VIEW_ORDER`/`VIEW_LABELS` приведены к эталонному порядку/именам диаграмм;
   `crosscutting` → «Traceability» + матрица трассируемости (`rTrace`, режим `trace`);
   вкладка аспекта открывается **своей нотацией** по умолчанию (ER/States/BPMN/Tree/Table/Traceability);
   тесты `runTopRow`/`runTraceability`)
   - **Источники эталона** (сверено): метамодель (`backend/metamodel.py`: `ASPECTS`/`NODE_TYPES`),
     нотации фронтенда (`ASPECT_RENDERERS`: `api`/`er`/`state`/`bpmn`/`sequence`/`tree`/`table`/`graph`
     + `c4`) и реальная модель **MLScan** (1681 узел / 1590 рёбер; фактически присутствуют 8 аспектов:
     structure, interface, data, behavior, process, access, deployment, quality).
   - **Эталонный состав диаграмм** — каждая есть проекция графа, нарисованная примитивами как в
     архитектурной документации:
     1. **C4** (Context → Container → Component) — structure;
     2. **Interfaces / API** (операции `ƒ` контрактов) — interface;
     3. **Sequence** (взаимодействия: lifelines + messages) — interface/process;
     4. **Data / ER** (сущности/атрибуты/цилиндры, связи-ромбы) — data;
     5. **States** (state machine: состояния/переходы/вход) — behavior;
     6. **Processes** (BPMN/activity: задачи/шлюзы/`flows_to`) — process;
     7. **Deployment** (узлы/среды/рантаймы, слои) — deployment;
     8. **Access** (роли/права/политики — матрица) — access;
     9. **Quality** (NFR/SLO/ограничения — таблица) — quality;
     10. **Traceability** (требования/решения ↔ элементы — матрица) — crosscutting/aggregation.
     Проверка полноты: набор покрывает **все 10 аспектов** метамодели; MLScan реализует 1–9.
   - **Правка:** ярлыки/состав `VIEW_ORDER`/`VIEW_LABELS` привести к этим типам (вместо «Processes/Data/
     States»), каждая вкладка → её нотация из `ASPECT_RENDERERS`; сопоставление «тип ↔ нотация» — в одном
     месте; добавить недостающую **Traceability**.

18. ✅ **R17.4 — данные диаграмм только из графа (+ RAG-заземление).**
   (реализовано/зафиксировано тестом `runTrustChain`: каждая нарисованная сущность есть в модели —
   диаграмма есть проекция графа; рендер-пути читают только `state.graph`)
   - Инвариант-тест: рендер-пути (`drawPane`, `drawCanvasNotation`, `renderC4Mermaid`) не читают
     файлы/документы; каждая сущность/ребро диаграммы — из графа, с `evidence` (код или документ).
   - Роль RAG: **заземление** описаний/трассируемости и наполнение графа (reconstruction), а не
     отдельный источник рендера. Диаграмм «из исходников в обход графа» быть не должно.

19. ✅ **R17.5 — валидация и сохранение правок человека (диаграмма → граф).**
   (реализовано/зафиксировано тестом `runTrustChain`: корректная правка инструкцией сохраняется в
   граф; некорректная — отклоняется gate'ом с объяснением, граф не меняется; round-trip проверен
   в R17.1/`runChatEdit`)
   - Любая правка в диаграмме = edit-транзакция: формальная валидация (`backend/graph_schema.py`,
     метамодель), referential actions, авто-ремонт; при ошибке — понятное объяснение, правка не применяется.
   - Сохранение — в **канонический граф** (канонизация + стабильный hash), с аудитом provenance
     (кто/когда/что) и записью сигнала (implicit feedback/журнал).
   - Round-trip тест: правка на диаграмме → граф валиден → перезагрузка → диаграмма отражает правку;
     некорректная правка отклоняется с причиной и не портит граф.

20. ✅ **R17.6 — грамматика инструкций-правок (rename / retype / connect).**
   (реализовано: `parseIntent` + чат-обработчик → `update_node {name}` / `update_node {type}` /
   `add_edge` через edit gate → граф → перепроекция; тесты `runEditGrammar`)

**Порядок R17:** R17.1 → R17.2 → R17.3 → R17.4 → R17.5. Решения — ADR-0022 (проекции графа / цепочка
доверия; **правки — intent/agent-first**) и ADR-0023 (правки → транзакции в графе). Эталон состава
диаграмм — из метамодели + нотаций фронтенда + модели MLScan (R17.3). Модель редактирования: **инструкция/
агент → edit gate → граф** (диаграмма остаётся проекцией; выделение на диаграмме/в дереве задаёт субъект
правки).

---

## G. Опыт сторонних проектов (Archify, Repomix)

Разобраны два открытых проекта. **Archify** (agent-skill для валидированных интерактивных
диаграмм) даёт идеи по доставке, проверкам и продуктовой поверхности диаграмм; **Repomix**
(упаковщик репозитория в AI-дружелюбный контекст) — по входному слою реконструкции. Оба
работают на стыке с поверхностью ArchIDE, поэтому берём **концепции, форматы и артефакты**
(списки правил, схемы, форматы вывода, Actions), но **не код и не зависимости** — ядро ArchIDE
остаётся на stdlib Python. Пункты 21–42.

### G1. Входной контекст реконструкции (Repomix)

21. ✅ **Дисциплина выбора файлов.** Введён приоритет как у Repomix: пользовательские паттерны →
    `.archideignore` / `.ignore` / `.gitignore` / `.git/info/exclude` (глубже — приоритетнее) →
    **встроенный список** (адаптация `src/config/defaultIgnore.ts`: `node_modules`, `dist`, `build`,
    `coverage`, кэши, `__pycache__`, `venv`, lock-файлы, `.env`, бинарь; gitignore-lite матчер
    `**`/`*`/`?`/якорь; `SKIP_DIRS` — по пути относительно репозитория). Вместо грубого байтового
    кэпа — **лимит на файл + отчёт** `ignored[{path,reason}]`/`truncated` (каждый путь — один раз).
    Место: `backend/context.py` (`collect_files`). Тесты: `G1 collect honours ignore files`,
    `G1 built-in defaults skip vendored directories`, `G1 collect reports what it excluded`,
    `G1 collect reports each excluded file once`, `G1 custom ignore patterns take precedence`.
22. ✅ **Проверка секретов перед отправкой в LLM.** Регулярный детектор (адаптация набора правил
    secretlint: AWS, приватные ключи, GitHub/OpenAI/Slack/Google-токены, строки подключения к БД,
    `password/token/api_key = value`) — новый модуль `backend/secrets.py` (`find`/`redact`) —
    исключает файл **до** формирования промпта и пишет причину в отчёт. Место: `context.py`/`secrets.py`.
    Тест: `G1 secrets are excluded from the context`.
23. ✅ **Контекст «структура — первой».** Формат промпта в духе XML-вывода Repomix: сводка →
    **дерево каталогов** → файлы. `prompt.directory_structure(files)`; блок `_sources_block`
    выводит «## Repository structure» **перед** телами файлов. Место: `backend/prompt.py`.
    Тест: `G1 the prompt carries the directory structure before the files`.
24. ✅ **Реальные токены и бюджет.** Приближённый stdlib-токенизатор (`context.approx_tokens`,
    `token_count`), **дерево токенов** (`token_tree` — суммы по каталогам). Настройка
    `context.token_budget` (+ `token_budget_strict`): `runner._budget_meta` пишет предупреждение
    при превышении и **падает** при строгом режиме (проверка базы и доков), числа — в `meta.context`
    (`tokens`/`token_budget`/`over_budget`). Backend-only: UI-настройки и браузерного теста нет
    (поверхности пока нет — фиксируется). Место: `context.py`, `runner.py`, `config.py`.
    [ADR-0026](../adr/ADR-0026-context-tokens-and-budget.md). Тесты: `G1 token counting …`,
    `G1 token tree …`, `G1 the token budget is configurable`, `G1 the token budget warns when exceeded`,
    `G1 a strict token budget fails the run`.
25. ✅ **Git-осознанность.** `context.recent_files(repo, limit=50)` — **локальный**
    `git -C repo log -n50 --name-only` (только корень work-tree `repo/.git`, без сети; иначе `[]`).
    `collect_files(..., recent=…)` ставит недавно изменённые файлы **первыми**, поэтому они выживают
    под бюджетом (не-git каталоги не меняются); счётчик — в отчёте и `meta.context`. Вставка
    diff/лога в промпт **отложена** (follow-up). Место: `context.py`, `runner.py`.
    [ADR-0027](../adr/ADR-0027-git-aware-file-priority.md). Тесты: `G1 recent files are read from
    git history`, `G1 changed files are prioritised`, `G1 a non-git directory has no recent files`.
26. ✅ **«Processors» для Helm и документов.** Новый `backend/processors.py` — механизм
    «паттерн → команда» (`{match, command, timeout, on_error}`; содержимое файла на **stdin**, stdout →
    контент; без shell; timeout; `on_error ∈ {fail,keep,skip}`). **Off по умолчанию**
    (`context.processors: []`); `runner` применяет до парсинга к коду и докам; обработанные пути —
    в `meta.context.processors`. Встроенный Helm-рендер R18.1 **сохранён** (аддитивно).
    [ADR-0028](../adr/ADR-0028-input-processors.md). Тесты: `G1 a processor transforms a matching
    file before parsing`, `G1 a processor error obeys onError`.
27. ✅ **Не доверять конфигам удалённого репозитория.** `collect_files(..., trust_ignore=False)` не
    читает игнор-файлы репозитория (только пользовательские паттерны + встроенные правила).
    `runner._trust_ignore(is_remote, …)`: локальный путь — доверяем; **клон по умолчанию — нет**;
    opt-in `context.trust_remote_ignore` + опциональный `context.trusted_ignore_sha256`
    (`_ignore_digest`, пин содержимого). Недоверие эмитит статус-событие.
    [ADR-0029](../adr/ADR-0029-remote-repo-trust.md). Тесты: `G1 remote repo ignore files are not
    trusted by default`, `G1 a cloned repo trusts ignore files only when allowed`.

### G2. Доставка и проверки (Archify)

28. ✅ **Атомарная доставка + receipt.** `model_store.atomic_write` (temp в том же каталоге →
    `fsync` → `os.replace`, очистка temp при сбое) и **sha256-receipt** `<name>.json.sha256`;
    `save_model` пишет модель+receipt атомарно; `delete_model`/GC (`maintenance`) чистят receipt.
    Провал записи **не портит** предыдущую модель. Место: `model_store.py`, `maintenance.py`.
    [ADR-0030](../adr/ADR-0030-atomic-delivery-and-receipt.md). Тесты: `G2 a model write leaves a
    sha256 receipt`, `G2 a failed write does not corrupt the model`.
29. ✅ **Машинночитаемые диагностики.** `backend/diagnostics.py` — единый конверт `{code, severity,
    subject, message, evidence, supported_fixes}` со **стабильными кодами** (`RULE_CODES`);
    нормализаторы `from_review`/`from_validation`/`from_diff` + `federate`. Интегрировано аддитивно:
    `review()`/`reconcile()` и `acceptance` отдают `diagnostics` (эндпоинт `/validate` не меняется).
    [ADR-0031](../adr/ADR-0031-machine-readable-diagnostics.md). Тесты: `G2 diagnostics carry stable
    rule codes`, `G2 acceptance diagnostics carry diff codes`, `G2 diagnostics federate review,
    validation and diff`.
30. ✅ **Layout-quality gates для SVG-C4 + browser visual-check.** `layoutAudit(svg)` в
    `frontend/app.js` измеряет отрендеренный SVG (экранные координаты) и рапортует стабильными
    кодами `layout.node_overlap`/`layout.edge_crossing`/`layout.label_edge_overlap`/`layout.text_too_small`;
    хук `window.__archideLayoutAudit`. Авто-раскладку Mermaid гейты **сообщают**, не предотвращают;
    визуальная проверка на 3–4 разрешениях **отложена**. Место: `frontend/app.js`, браузерные тесты.
    [ADR-0032](../adr/ADR-0032-layout-quality-gates.md). Тесты: `G2 layout gates pass on a clean
    diagram`, `G2 layout gates reject a crossing diagram`, `G2 layout gates reject overlapping nodes`,
    `G2 the layout audit runs on the live C4 diagram`.
31. ✅ **Стабильные авторские координаты (layout IR).** Layout-хранилище хранит `positions` +
    **`routes`** (авторские контрольные точки связей; `layouts._clean_routes`, round-trip, неверный
    формат → 400). SVG-проекция использует авторскую точку вместо авто-изгиба; `autoLayout`/`reset`
    очищают маршруты (авто-раскладка — fallback). Редактор маршрутов в UI — follow-up. Место:
    `layouts.py`, `frontend/app.js`. [ADR-0033](../adr/ADR-0033-layout-ir.md). Тесты: `G2 the layout
    store keeps authored routes`, `G2 authored positions drive the projection`, `G2 an authored route
    is drawn as the edge control point`, `G2 authored positions survive a page reload`.

### G3. Продуктовая поверхность диаграмм (Archify)

32. ✅ **Deep links и режимы focus/reach/route.** Состояние вида во фрагменте URL (`#level=N`,
    `#focus=ID`, `#reach=ID`, `#route=A~B`); парсится из `location.hash` при загрузке и на
    `hashchange`. `reach` — достижимость по связям (`edges`, оба направления), `route` — кратчайший
    путь A→B (клиентский BFS). `state.deep` ограничивает проекцию и подсвечивает узлы; смена
    уровня/фокуса пишет фрагмент (вид делим). Место: `frontend/app.js`.
    [ADR-0034](../adr/ADR-0034-deep-links.md). Тесты: `G3 a #level deep link opens that C4 level`,
    `G3 a #focus deep link scopes the diagram to the node`, `G3 a #reach deep link shows the reachable
    set`, `G3 a #route deep link shows the path between two nodes`, `G3 the view state is written back
    to the URL`.
**V1 ✅ (вне нумерации, по запросу пользователя).** Визуальный язык диаграмм по мотивам ★Archify:
темы (light/dark) + пресеты `classic`/`blueprint`/`sketch` (переключатели + localStorage), единая
**kind-палитра** (`C4_PALETTE` — общий базис SVG+Mermaid; **дефолт обновлён** на современный вид и
виден сразу), node-cards со скруглением по пресету и **тенью** (`card-shadow`),
рёбра с **open-chevron** наконечником и **label-pill**, поле-сетка/точки по пресету.
[ADR-0035](../adr/ADR-0035-diagram-visual-language.md). Тесты: `V1 …` (браузер 7 шт). Остаток
(share-card/экспорт, story) — G3 пп. 33–34.
33. ✅ **Экспорт SVG/PNG/WebP + share card.** `exportSvgString` (самодостаточный SVG: viewBox по bbox,
    фон, встроенный стиль), `exportDiagram('svg'|'png'|'webp')` (растр ×2 через canvas) и **share-card
    1200×630** (заголовок модели + диаграмма + подпись); кнопки `⤓ svg`/`⤓ png`/`▣ card` +
    `window.__archideExport`. Экспорт — для SVG-рендера. [ADR-0036](../adr/ADR-0036-diagram-export-and-share-card.md).
    Тесты: `G3 export: the diagram exports as SVG/PNG/WebP`, `G3 export: the share card is 1200x630`,
    `G3 export: the export buttons are present`.
34. ✅ **Story/презентация (+ видео — отложено).** `▶ story` открывает **авто-тур** из графа
    («Overview» → System/Container/External в порядке иерархии); шаг переиспользует проекции
    (`state.deep` focus + level). Панель с подписью, таймлайном-точками, `i / n`, `‹ ›`, `✕`;
    клавиши ←/→/Esc; `window.__archideStory*`. **Story video 1080p** (MediaRecorder) **отложено** —
    недетерминировано в CI. [ADR-0037](../adr/ADR-0037-story-presentation.md). Тесты: `G3 story: opens
    with an auto-generated tour`, `G3 story: next advances the step and caption`, `G3 story: prev goes
    back a step`, `G3 story: close leaves presentation`, `G3 story: the timeline shows one dot per step`.
35. ✅ **`guide`-рекомендатель.** `backend/guide.py` — детерминированный подбор аспекта по вопросу
    (ключевые слова/синонимы 10 аспектов; имя аспекта — сильнейший сигнал) и типа диаграммы;
    `POST /api/guide {q}`. UI: поле `guide: ask…` + `◎ guide` и команда палитры → открывает
    рекомендованный аспектный вид (`setView`); `window.__archideGuide`. [ADR-0038](../adr/ADR-0038-guide-recommender.md).
    Тесты: `G3 guide: suggests an aspect for a question`, `G3 guide: is deterministic`, `G3 guide: names
    the diagram type and reason`, `G3 guide: a recommendation opens an aspect view`, `G3 guide: the guide
    control is present`, `G3 guide: the command palette lists the guide command`.
36. ✅ **Архитектурная дельта во времени.** `graphdiff.delta(before, after)` — `added/removed/changed/moved`
    + `edges.added/removed` + `summary` + **receipt** (`before/after_sha256`) + `verdict` (идентичность по
    **id**); `POST /api/delta {before, after}` (или имена моделей); коды `delta_*` + `diagnostics.from_delta`;
    команда палитры «Architecture delta…» + `window.__archideDelta`. [ADR-0039](../adr/ADR-0039-architecture-delta.md).
    Тесты: `G3 delta: reports added/removed/changed/moved`, `G3 delta: carries a receipt`, `G3 delta: is
    deterministic`, `G3 delta: a delta reports counts`, `G3 delta: the last delta is kept`, `G3 delta: the
    palette exposes a delta command`.

### G4. Распространение (Archify, Repomix)

37. ✅ **MCP-сервер.** `archide-poc/mcp_server.py` — stdlib MCP поверх **stdio** (JSON-RPC 2.0:
    `initialize`/`tools/list`/`tools/call`); read-only инструменты `archide.list_models/get_model/validate/
    review/coverage/guide/delta` поверх ядра (без выполнения кода и записи; без сети). Запуск:
    `PYTHONPATH=archide-poc python3 archide-poc/mcp_server.py`. [ADR-0040](../adr/ADR-0040-mcp-server.md).
    Примечание: инструменты — read-only; запуск **реконструкции** (LLM/инфра) и HTTP-транспорт — вне пункта.
    Тесты: `G4 mcp: initialize reports protocol + server info`, `G4 mcp: tools/list exposes the archide
    tools`, `G4 mcp: tools/call validate returns a result`, `G4 mcp: an unknown tool is an error`.
38. ✅ **Agent Skill / `llms.txt`.** Корневой `llms.txt` (карта проекта: суть, точки входа MCP/HTTP/UI,
    ссылки) и `skills/archide/SKILL.md` (frontmatter `name`/`description`; когда применять, вызов через
    MCP `archide.*` и HTTP API, примеры, оговорки). Поверхность только из документации.
    [ADR-0041](../adr/ADR-0041-agent-skill-and-llms.md). Тесты: `G4 llms.txt exists and maps the
    entrypoints`, `G4 the archide skill has valid frontmatter`, `G4 the skill documents the MCP tools`.
39. ✅ **GitHub Action (drift guard).** `archide-poc/ci_drift.py` — приёмочный `graphdiff.diff` цель↔результат,
    delta-JSON и **exit 1 при дрейфе** (`--fail-on-drift`); `.github/actions/archide-drift/action.yml` —
    **composite** action (`target`/`result`/`fail-on-drift`/`output`). Без LLM/сети. Авто-рендер
    диаграммы/комментария в PR отложен (нужен браузер в CI). [ADR-0042](../adr/ADR-0042-github-action-drift-guard.md).
    Тесты: `G4 ci: exit 0 when the result matches the target`, `G4 ci: fail-on-drift fails when elements are
    missing`, `G4 the drift action is a composite action`.

### G5. Инженерные практики (Archify, Repomix)

40. ✅ **Property-based тесты детерминированного ядра.** Детерминированный (seeded, stdlib) генератор
    случайных графов и инварианты: `normalize` идемпотентна, `model_hash` стабилен при порядке ключей,
    **срез не добавляет элементов** (и не бросает), **валидация тотальна**. [ADR-0043](../adr/ADR-0043-property-based-core-tests.md).
    Тесты: `G5 props: normalize is idempotent`, `G5 props: model hash is stable under key order`,
    `G5 props: a slice never adds elements`, `G5 props: validation of random graphs is total`. Инварианты
    merge/reconcile — отдельной задачей.
41. ✅ **Бенчмарки.** `archide-poc/benchmarks.py` (офлайн, stdlib): `--cases <dir>` (кейс = `reference.json`
    + `result.json` + `meta.json`); метрики — **покрытие узлов** (через `graphdiff.diff`), **edge-fidelity**
    (precision/recall/F1), **токены/время** из меты; агрегат и JSON-отчёт; бенчмарки **не гейтят**.
    [ADR-0044](../adr/ADR-0044-reconstruction-benchmarks.md). Тесты: `G5 bench: computes fidelity and
    coverage`, `G5 bench: passes through time and tokens`, `G5 bench: aggregates across cases`. hyperfine-стиль
    повторных замеров — отдельной задачей.
42. ✅ **Линт-правила и лимиты.** `backend/lint.py` — правила `lint.secret` (общий детектор секретов,
    без дублирования), `lint.file_too_large`, `lint.file_too_long` + `lint_files`; CLI `archide-poc/lint.py`
    (обход файлов, `--max-bytes`/`--max-lines`, **exit 1** при находках); коды `lint.*` + `diagnostics.from_lint`.
    [ADR-0045](../adr/ADR-0045-lint-rules-and-limits.md). Тесты: `G5 lint …` (API 4 шт). **Раздел G (пп. 21–42) закрыт.**

**Что не берём:** стек и зависимости (ArchIDE — stdlib Python); отказ Archify от общего графа
(это противоположность ядру ArchIDE); позиционирование «упаковать репозиторий в файл» (Repomix) —
результат ArchIDE всё равно каноническая модель, а упаковка для нас лишь вход.

**Приоритет G:** `21 → 22 → 23` (дешёво, на stdlib, сразу улучшают качество и безопасность
реконструкции), затем `24 → 25` (токены/бюджет, git-осознанность) и `26` (processors для Helm);
`28–31` (доставка/гейты) — отдельным блоком; `37–39` (распространение) и `40–42` (практики) — по
готовности. Каждый пункт при реализации получает ADR и запись в `docs/RELEASES.md`.

---

## Порядок и критерии готовности

- **Порядок:** F (R17: диаграммы-проекции графа, редактируемость, дерево, типы артефактов) →
  G1 (входной контекст: дисциплина файлов, секреты, структура-первым) → A2 → A3 → B (агент) →
  C (реальная реконструкция → настоящая C4) → G2/G3 (доставка и поверхность диаграмм) → D → E →
  G4/G5 (распространение и практики).
  F, A1–A3 и G1–G3 — UI/граф/контекст, не зависят от внешнего LLM; B–E и G4 требуют внешнего
  LLM/инфраструктуры (R18+).
- **Definition of done для пункта:** тесты (API/браузер) зелёные, `bash tests/run_e2e.sh` **PASS**,
  обновлены `docs/RELEASES.md` (+ADR при новом решении), при UI-изменениях — свежий скриншот в
  `docs/screenshots/` и на главной странице (README).