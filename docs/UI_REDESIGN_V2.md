# ArchIDE — предложение по редизайну интерфейса, v2 (IDE-каркас)

Статус: **предложение** (база согласована — IDE-каркас; реализация по шагам после
согласования сценариев/тестов, см. `../AGENTS.md` п.3). Предыдущее предложение —
[`UI_REDESIGN.md`](UI_REDESIGN.md) (варианты A/B/C). Этот документ — его развитие:
тот же принцип «graph-first + аспект-линза + агент-со-пилот», но каркас доводится до
**IDE-подобного рабочего места** по образцу зрелых продуктов.

Прогресс: **UX-1a — лента разделов (Activity Rail) + статус-бар** внедрены (additive,
id и раскладка панелей не менялись); **UX-2a — вкладка Problems** в нижней панели
(ошибки валидации + нарушения ограничений, ссылка на Validation); **UX-2b — вкладка
Trace** (диалог, обратная связь, аудит шлюза); **UX-2c — вкладка Diff** (приёмка:
целевая vs результирующая модель); **UX-2 quick-fix** — Problems `Fix`/`Alt+Enter`
применяет детерминированные правки через gate; **UX-3b — второй пейн канваса (split)** для
мультиаспекта. **UX-3a/3c — плавающие аспект-окна удалены**: просмотр аспектов полностью
в канвасе (подзакладки + нотации + sequence-фильтр + split), ассистенты artifacts/coverage —
в Report-модалке; память вида сведена к одному стору, хоткеи `,`/`.` — на активный аспект.
Браузерные тесты
`UX-1 …`/`UX-2 …`/`UX-3 …` в `tests/browser/test_ui.mjs`, e2e зелёный.

## 1. Текущее состояние и болевые точки

Фактическая поверхность (по `archide-poc/frontend/index.html`, `frontend/app.js`,
`SCENARIOS.md`, `IMPLEMENTATION_PLAN.md`):

- Топ-бар: проект, `＋Project`, тема, `⌘K`, `⚙ Setup`, `📊 Report`.
- Левый сайдбар с легаси-панелями **5 View(slice)**, **8 Generate**, **9 Architect scenario**
  одной лентой (к операциям нужно скроллить).
- Канвас: подзакладки аспектов, группировки/раскладки, тулбар (крошки, фильтр
  источников, уровень, поиск, зум, экспорт), дерево C4, плавающие аспект-окна.
- Правый инспектор элемента.
- Нижний drawer: **Events | Agent | Projects | Validation**.
- Модалки: Setup, Report, New project, Template, Palette.

Проблемы (частично совпадают с `UI_REDESIGN.md` §1; UI-1…UI-6 и Ф10 внедрены лишь
частично):

1. **Легаси-панели 5/8/9** всё ещё занимают ширину и дублируют доступ, который уже
   есть иначе (палитра/инспектор/Report).
2. **Операции оторваны от элемента**: work package / метки / impact / кодогенерация
   требуют ручного ввода `id` в поле *Node*.
3. **Плавающие аспект-окна** перекрывают граф, не помнят позиции, при нескольких —
   «стопка».
4. **Разбросанность проектной работы**: проекты/реконструкция/загрузка/экспорт/
   документация живут между топ-баром, вкладкой Projects и чатом.
5. **Нет единого «problems»-хаба**: валидация, ограничения, сироты, evidence, дифф
   приёмки и лента разнесены по разным вкладкам/панелям.
6. **Агент и результат его работы не соединены**: чат и семантический дифф правок —
   в разных местах, нет review-потока accept/reject.

## 2. Анализ UX аналогичных продуктов

| Продукт / класс | Берём | Не берём |
|---|---|---|
| **Structurizr** (C4-as-code, эталон C4) | «Одна модель → много видов» как проекции; **Inspections/lints** (проверки в контексте); дружелюбность к версиям | DSL-first (граф текстом) |
| **IcePanel** (C4 SaaS: «living model… agents can reason with») | **Multi-level diagramming** с drill-down; **Flows** поверх структуры; **Tags/perspectives** как оверлеи для аудитории; **Dependencies view** (входящие/исходящие связи объекта); **Drafting: current vs future**; governance-бейджи (owner/status/risk); «ask about this object» | Тяжёлый многопользовательский SaaS |
| **Archi** (ArchiMate) | Триада **Model Tree + Canvas + Properties**; слои/аспекты цветом; «magic connector»; матрица связей | ArchiMate-строгость и палитра форм |
| **diagrams.net / Miro / FigJam** | Доступный canvas + shape-panel + format-panel; frames как контейнеры; комментарии | Freeform-хаос без модели |
| **Neo4j Bloom / Obsidian graph** | Инспектор узла; **expand/collapse соседей**; «local graph» вокруг выделения; сохранённые «сцены» | Отсутствие доменной модели |
| **Sourcegraph / Sourcetrail / CodeSee** | Поиск-первым; **breadcrumbs/symbol path**; списки связей; **guided tours**; аннотации | Code-only фокус |
| **CodeCharta / Understand** | **Метрики на графе** (размер/цвет = сложность/риск); матрица зависимостей | Одномерные визуализации |
| **VS Code** | **Activity Bar + Primary/Secondary Sidebar + Editor Groups + Panel + Status Bar**; `⌘K`/`⇧⌘P` палитра и `⌘P` quick-open; **minimap, breadcrumbs, Outline, Problems, Timeline**; Zen-mode; сохранение раскладки | Текстовый редактор |
| **JetBrains** | Dockable/floatable tool windows; Search Everywhere; **quick-fix (Alt+Enter)** на проблеме; Structure-панель | Тяжесть IDE |
| **Figma** | Canvas + **Layers (дерево)** + **Properties inspector** + toolbar; выбор-в-контексте | Мультиплеер-курсоры (позже) |
| **Cursor / Windsurf / Copilot** | Чат-панель с **context chips** (`@selection`, `@file`); **inline diff accept/reject**; «apply»; plan-режим | Редактирование файлов |
| **Grafana** | **Explore**-режим (свободное исследование); сохранённые views; переменные/фильтры | Метрические дашборды |

**Вывод.** Зрелые аналоги сходятся к каркасу: **иконочный Activity Rail + контекстный
навигатор + центральный canvas-как-дом + правый инспектор + нижняя консоль +
командная палитра + status bar**. У ArchIDE есть уникальный слой — **агент как
со-пилот** и **аспекты-линзы** — его делаем первоклассным, а не прячем в панелях.

## 3. Принципы

1. **Graph-first, IDE-каркас.** Канвас — «дом»; все панели сворачиваются и ресайзятся.
2. **Element-centric.** Любое действие — на элементе (инспектор) или на пустом
   канвасе; без ручного ввода `id`.
3. **Aspect = lens.** Аспект — режим канваса + **overlay** + **split**; мультиаспектность
   сохраняется.
4. **Problems-first.** Валидация/ограничения/сироты/evidence/дифф — в одном
   **Problems/Diff**-хабе снизу, с **quick-fix** (Alt+Enter).
5. **Agent as co-pilot.** Правый pane, контекст-чипы, **семантический дифф accept/reject**
   до commit, команды чата — через тот же gate.
6. **Current vs Target.** Оверлей «текущая ↔ целевая/результат» (IcePanel Drafting) поверх
   существующего `graphdiff`.
7. **Progressive disclosure + keyboard-first.** Редкое — в палитру `⌘K`/`⇧⌘P`; частое — на
   канвасе и хоткеями.
8. **Ничего не теряется.** Меняем способ доступа; **id элементов и API не меняем**
   (браузерные тесты не ломаются).

## 4. Целевой каркас

```
┌───────────────────────────────────────────────────────────────────────────────────┐
│ ▣  Model bar   TripApproval ▾ · model trip-approval ▾ · System › Trip API   ⟳ Run  ⌘K│
│                   [C4][Data][Behavior][Process]… lenses · view ▾ · all|code|docs    │
├──────┬──────────────────────────────────────────────────────┬──────────────────────┤
│ ◦    │                                                      │  Inspector | Agent   │
│Graph │                                                      │  ──────────────────  │
│Report│                  C A N V A S   (home)                 │  Trip API · Component │
│Agent │        аспект-линзы, overlay/split, current↔target    │  aspects: •data(3)…  │
│Runs  │                                                      │  actions: ✎ ＋ 🔗 📦 │
│Docs  │        ┌────────┐    ┌────────┐    ┌────────┐         │  where used / deps   │
│Setup │        │Trip API│───▶│Approvals│───▶│Postgres│         │  evidence / history  │
│      │        └────────┘    └────────┘    └────────┘         │  ── chat + diff ──   │
│      ├──────────────────────────────────────────────────────┴──────────────────────┤
│      │  Console:  Activity │ Problems ⚠3 │ Diff │ Validation │ Trace   (auto-open) │
├──────┴──────────────────────────────────────────────────────────────────────────────┤
│ status: project · model #hash · L2 · runner docker · agent builtin · valid ● 112/90 │
└───────────────────────────────────────────────────────────────────────────────────────┘
```

### Зоны

- **Activity Rail** (узкая слева): переключает контекстный навигатор —
  **Graph · Report · Agent · Runs · Docs · Setup**. Активный проект/модель — в Model bar.
- **Navigator** (контекстный сайдбар):
  - *Graph* → дерево C4 (сущности), список аспектов, фильтры, сводка Problems.
  - *Runs* → история прогонов (repo/agent/status/время) + «Rerun».
  - *Docs* → документы пользователя + RAG-поиск/загрузка.
  - *Setup* → дерево настроек (LLM/agent/context/storage/gateway/codegen/auth).
  - *Report* → переход в полноэкранный Report workspace.
- **Canvas** (центр):
  - **Lens tabs** (аспекты) + **view-type ▾** (C4/API/ER/State/BPMN/Table/Graph/Sequence);
    **overlay** (несколько аспектов) и **split** (вторая панель рядом).
  - Тулбар: крошки, уровень L1–L4, поиск узла, зум ⇧/⇩/−/+/⌂,
    **current↔target overlay**, экспорт SVG/JSON.
  - Дерево C4 → Navigator; плавающие окна → линза/сплит (опционально «pop-out»).
- **Правая колонка** — вкладки **Inspector | Agent**:
  - *Inspector*: имя/тип/родитель/evidence, **чипы аспектов** «где участвует»,
    действия (rename/create-inside/link/focus/delete/validate), **Where used /
    Dependencies**, impact/история, owner.
  - *Agent*: строки контекст-чипов (`@selection`, `@aspect`, `@model`, `@doc`), чат, дифф (см. §6).
- **Console** (низ): **Activity · Problems · Diff · Validation · Trace**; авто-открытие при
  прогоне/ошибке.
- **Status bar**: проект, модель+хеш, уровень, runner, агент, индикатор валидности,
  узлы/рёбра, состояние шлюза.
- **Report workspace** (полный экран): **Validation · Metrics (per-aspect) ·
  Coverage (требования + матрица) · Traceability · Conformance · Acceptance (diff
  target↔result) · Documentation** + экспорт. Сюда переезжают панели 8 и 9 целиком.

## 5. Модель взаимодействий

| Действие | Результат |
|---|---|
| Клик по узлу | Inspector: свойства, чипы аспектов, действия, where-used/deps, evidence |
| Клик по чипу аспекта | **Lens**: канвас → нотация аспекта с фокусом; «← к C4» / `Esc` |
| Двойной клик по узлу | Внутрь (следующий уровень C4) |
| Клик по пустому канвасу | Создать узел / связь / вставить |
| `⌘K` / `⇧⌘P` | Командная палитра (все операции) |
| `⌘P` | Quick Open: узел / модель / вью / документ |
| `Alt+Enter` на проблеме | **Quick-fix** правкой-транзакцией (через gate) |
| `A` / `E` / `Space` | Линза аспекта / правка / агент для выделенного |
| `,` / `.` | Листать вид в активной линзе |
| `R` | Мастер прогона (repo/agent/context) |
| `Esc` | Назад: линза → C4 → закрыть панель |
| Drag | Перетаскивание узлов (раскладка сохраняется); панорама; колесо — зум |

**Мультиаспектность** (ключевое требование, `IMPLEMENTATION_PLAN.md` §«Ключевое
требование UI»): **overlay** (аспекты поверх структуры + кросс-подсветка), **split**
(две докапанные панели рядом, общий фокус/уровень/выделение), **tabs** (по одному).
Свободно плавающих окон нет.

## 6. Агент как со-пилот (review-поток)

- Правый pane, вкладка **Agent**, **context chips**: `@selection`, `@aspect`, `@level`,
  `@model`, `@doc` — без ручного ввода `id`.
- Поток: **намерение → уточняющие вопросы → семантический дифф (accept/reject по hunks) →
  apply-транзакция через gate → авто-доработка зависимых частей → commit**. Дифф
  показывается в консольной вкладке **Diff** и подсвечивается на канвасе
  (что добавлено/изменено/удалено).
- Команды чата (бэкенд Ф10.5/Ф11): `reconstruct`, `design`, `add/rebuild aspect`,
  `проверь/почини`, `ask/rag`, `add/link/delete` — доступны и из чата, и из палитры;
  оба пути через один gate.
- RAG: вкладка **Docs** (загрузка md/csv → preview → confirm), вопрос — режим чата,
  «Answer to verify» — в Inspector/Report.

## 7. Сохранение функциональности (карта «было → стало»)

| Возможность (сейчас) | Где в новом UI |
|---|---|
| Панели 1–4 (repo/LLM/context/storage) | `Setup` в Activity Rail; мастер прогона `R` |
| Панель 5 View(slice) | Тулбар канваса (уровень/слои/Focus) + `⌘K` |
| Панель 8 Generate | Inspector (для элемента) + Report + `⌘K` |
| Панель 9 Architect scenario | Inspector + Report + Problems/Diff + `⌘K` |
| Projects (создать/открыть/загрузить/импорт/экспорт/документация/реконструкция) | Model bar selector + `Runs`/`Docs` navigator + палитра |
| Agents registry / volume / gateway lease+audit / metamodel | `Setup` → Agents/Storage/Gateway; Console → **Trace** |
| Events (лента) | Console → **Activity** (авто-появление) |
| Validation pane | Console → **Problems** / **Validation** + Report → Validation |
| C4 по уровням, крошки, зум, поиск, layout | Canvas + Navigator |
| Аспекты (подзакладки/overlay/split/линза/виды/sequence/экспорт SVG) | Lens tabs + `view ▾` + overlay/split + `⤓ all` |
| Плавающие аспект-окна | Линза/сплит (опц. pop-out) |
| Редактирование (add/rename/delete/link/child, referential actions, impact, auto-repair, constraints, ownership, expected_hash) | Inspector + canvas + Problems quick-fix |
| RAG (attach/preview/search/→prompt/verify grounding/requirements) | `Docs` navigator + Agent chat + Report |
| Dialogue/feedback (👍/👎, provenance) | Console → **Trace** + на ответах агента |
| Command palette, темы, сохранение состояния, resize, demo, auth | Без изменений (id сохраняем) |
| Экспорт/импорт графа и документации, handoff-пакет | Model bar меню + палитра + Report |

## 8. Информационная архитектура (экраны)

1. **Graph** (по умолчанию): Navigator(модель) + Canvas + Inspector/Agent + Console.
2. **Report** (полный экран): Validation · Metrics · Coverage/Traceability · Conformance ·
   Acceptance · Documentation.
3. **Agent**: каркас Graph с раскрытым правым pane (чат + diff).
4. **Runs**: список прогонов + Activity.
5. **Docs**: документы/RAG.
6. **Setup**: настройки.
7. Модалки: Run-wizard (`R`), Setup-advanced, New project, Template, Palette/QuickOpen,
   Diff-review.

## 9. Технические принципы

- Без сборки: vanilla JS + self-contained SVG (как сейчас).
- **Стабильные id и API** (браузерные тесты `tests/browser/test_ui.mjs` опираются на id) —
  меняется раскладка, не контракт.
- Персистентность состояния: активный rail, раскладка панелей, линза, уровень,
  overlay/split, current↔target, тема.
- Доступность: фокус-порядок в палитре/инспекторе, aria-роли, хоткеи.
- Производительность: рендер только видимого уровня; ленивая инициализация панелей.

## 10. План миграции (тесты — до реализации, `../AGENTS.md`)

Каждый шаг: **сначала браузерные тесты (red)**, затем реализация, затем
`bash tests/run_e2e.sh`; id/API не меняются.

1. **UX-1. Каркас IDE.** Activity Rail + Navigator + правая колонка (Inspector|Agent) +
   Console + status bar; легаси-панели 5/8/9 за флагом. Тесты: rail переключает навигатор;
   слои сворачиваются; статус-бар отражает модель/валидность.
2. **UX-2. Problems-first.** Console-вкладки Problems/Diff/Validation/Trace; quick-fix
   Alt+Enter. Тесты: проблема → quick-fix правит модель через gate.
3. **UX-3. Линзы и мультиаспект.** Lens tabs + overlay/split; убрать плавающие окна
   (или pop-out). Тесты: overlay показывает N аспектов; split — две панели; вид
   запоминается.
4. **UX-4. Agent review.** Context chips + семантический дифф accept/reject + apply.
   Тесты: дифф, отклонение, применение.
5. **UX-5. Report workspace.** Полный экран с вкладками Validation/Metrics/Coverage/
   Traceability/Conformance/Acceptance/Documentation. Тесты: вкладки, экспорт.
6. **UX-6. Current↔Target.** Оверлей целевой/результатной модели из `graphdiff`.
   Тесты: переключение, вердикт.
7. **UX-7. Доводка.** Хоткеи, персистентность, тема; переснять `docs/screens`,
   обновить `ARCHITECT_GUIDE_UI.md`; синхронизировать `UI_REDESIGN.md`,
   `Concept.md`, `ARCHITECTURE.md`.

Риски: сохранение id для тестов (снимается неизменностью id), объём vanilla-JS
(инкременты + общий `drawPane`), регресс раскладки (покрыть тестами на ResizeObserver).

## 11. Открытые вопросы

1. Плавающие аспект-окна: убрать совсем или оставить как «pop-out» (второй экран)?
2. Нужны ли **guided tours** (CodeSee-подобный вводный обход модели) в этом же блоке?
3. Current↔Target: оверлеем на одном канвасе или двумя панелями (split)?
