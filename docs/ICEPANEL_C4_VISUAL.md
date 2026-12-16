# C4-визуализация как в IcePanel: примитивы, управление и варианты реализации

Отдельный (внерелизный) документ. Разбирает визуальный язык и механизмы управления
IcePanel, сопоставляет с текущим рендером ArchIDE и предлагает **варианты реализации**
примитивов C4 с такой же выразительностью. Связанные: [`UI_REDESIGN_V2.md`](releases/r10-ui-redesign/ARCHITECTURE.md),
[`GRAPH_MODEL.md`](GRAPH_MODEL.md).

---

## 1. Что делает IcePanel (визуальный язык и управление)

**Примитив элемента (object card):**
- скруглённый прямоугольник; **иконка** (привязана к «technology choices»);
- **имя** (жирное) + **display description** (краткое описание);
- **technology choices** (стек/технология) подписью;
- **abstraction** (Actor / System / Group / App / Store / Component) и **internal/external**;
- **status badge** (Live / Future / Deprecated / Removed) с цветом (например, Future — жёлтый);
- опционально **owner/team**, **domain**, **tags**.

**Связи (connections):**
- линия со **стрелкой и подписью** между элементами; направление важно;
- список связей у объекта; **Dependencies view** — сфокусированные входящие/исходящие
  зависимости (кто зависит / от кого зависит), «direct/lower» уровни (число связей = unique direct).

**Группы (groups) и границы:** контейнеры-границы, объединяющие элементы (scope).

**Многоуровневость:** Context → App (Container) → Component; **zoom in/out + breadcrumb**;
**model viewer** (авто-раскладка всего графа).

**Истории и перспективы:**
- **Flows** — нумерованные шаги по связям (data/user journey) поверх структуры;
- **Tags** — оверлеи-перспективы для разных аудиторий;
- **Drafting** — current vs future (через status-цвета);
- **Domains / Landscape** — разбиение модели на домены.

**Взаимодействия:**
- левый **тулбар `+`** → drag&drop элемента на канвас; «перетащи связь в пустое место» →
  создаётся новый объект и связь;
- выбор объекта → **правая панель деталей** (иконка, имя, connections, status, owner, tags,
  technology, description, история), правка синхронизируется везде;
- `Backspace/Del` — **убрать из диаграммы** (не из модели); **удалить из модели** — в
  Model Objects (с подтверждением и списком последствий);
- 3-dot меню объекта; массовые операции; поиск/фильтры.

## 2. Рендер ArchIDE (что уже есть)

Три рендера, переключатель `▦` и `?renderer=mermaid|canvas|svg`:

- **Mermaid (R16, основной рендер C4)** — `flowchart` + `subgraph`-зоны, C4-классы;
  вписывается в ширину окна, вертикальный скролл, зум (−/%/+/fit, Ctrl/⌘+колесо);
  единый `C4_PALETTE` для SVG/канваса/Mermaid; [ADR-0021](adr/ADR-0021-mermaid-c4-rendering.md).
- **Canvas (R12)** — карточки: **иконка по типу**, имя, `technology · type`, `display`,
  **status-badge**; границы-рамки; камера (pan/zoom), drag/add/connect, culling/LOD,
  a11y-зеркало; [ADR-0017](adr/ADR-0017-c4-canvas-renderer.md).
- **SVG** — нотации аспектов (ER/BPMN/state/tree/table/sequence), формы `C4_KIND`,
  границы `c4-boundary`, связи с `marker-end`.

Плюс: **виды по логике Structurizr (R15)** — landscape/context/container/component
(один уровень на диаграмму, scope-рамка, внешние снаружи, дрилл-даун; [ADR-0020](adr/ADR-0020-structurizr-views.md));
**группировка (R14)** — boundary-рамки по иерархии, cluster layout ([ADR-0019](adr/ADR-0019-c4-boundary-grouping.md));
**иерархическая агрегация (R13)** — анализ по scope-областям ([ADR-0018](adr/ADR-0018-hierarchical-c4-aggregation.md));
уровни L1–L4, крошки, срезы, аспекты-подзакладки, split, линза, ресайз, перетаскивание
с сохранением раскладки, инспектор элемента (id/type/name/parent/evidence).

## 3. Разрыв (gap) → статус

| Примитив/механизм IcePanel | У нас |
|---|---|
| Иконка по технологии/типу | ✅ canvas: иконка по **типу** (по технологии — нет) |
| Technology choices | ✅ canvas: `technology · type` на карточке |
| Display description на карточке | ✅ canvas: `display` |
| Status badge (Live/Future/Deprecated/Removed) | ✅ canvas: status-badge (+ `deviation` при слиянии) |
| Owner/team, Tags, Domain | частично: `owner` в edit gate; tags — нет |
| Левый `+` палитра с drag&drop | ✅ canvas: палитра «＋» + drag&drop |
| «Связь в пустое место → новый объект» | ✅ canvas: connect-new |
| Правая панель деталей объекта (rich) | ✅ canvas: детали выбранного элемента |
| Remove-from-view ≠ Delete-from-model | частично: Delete (referential actions) есть |
| Dependencies focus view | нет |
| Flows (нумерованные шаги) | есть `sequence`-нотация, но не оверлей по связям |
| Tags/perspectives оверлей | аспекты/split (близко) |
| Drafting (current vs future) | нет (есть graphdiff/приёмка) |

**Реализовано в R12–R16:** карточки с иконкой/technology/display/status (вариант **A**),
левая палитра `+` с drag&drop, connect-new, панель деталей, boundary-группы, C4-виды
(Structurizr-логика) и Mermaid-рендер. **Осталось из плана:** Dependencies-focus, Flows-оверлей,
Tags-оверлей, current↔future, remove-from-view ≠ delete.

## 4. Расширение модели данных (минимально инвазивное)

Добавить **опциональные** поля узла (валидатор остаётся терпимым, канонизация их сохранит):
`technology`, `status` (`live|future|deprecated|removed`), `owner`, `tags[]`,
`display` (краткое описание). UI показывает их, если заданы; конструктор-агент может их
заполнять. Всё — обратносовместимо (старые модели без полей рендерятся как сейчас).

## 5. Целевые примитивы (спецификация)

- **Node card**: `[icon] Name` (bold), вторая строка — `technology · type`, третья — `display`;
  правый верхний угол — **status badge**; dashed border для external; header band для App/Container.
- **Connector**: cubic/polyline путь, **стрелка**, подпись типа/технологии, hover-подсветка
  входящих/исходящих; опционально «flow»-режим с номерами.
- **Boundary/group**: заголовок + фон-подложка, вложенность (containers/deployment).
- **Legend/палитра**: цвета по типу, иконки по технологии, статус-цвета.

## 6. Варианты реализации рендера

### Вариант A — параметрический SVG-«кит» (расширение текущего `drawPane`)
Функции `nodeCard(node)`, `connector(edge)`, `boundary(group)`, **спрайт иконок** (inline SVG
symbols), тема-токены. Карточка рисуется SVG-примитивами (`rect`, `text`, `image/use`).
- **+** без внешних зависимостей, self-contained, ложится на текущий код; экспорт SVG «из коробки».
- **−** ручная вёрстка текста/иконок; инлайн-редактирование и rich текст — трудоёмко;
  переполнение длинных описаний.

### Вариант B — гибрид: SVG (связи/границы) + HTML-карточки
Связи/границы — SVG; карточки — HTML-слой (`foreignObject` или абсолютный div-слой),
синхронизированный с пан/зум-трансформом.
- **+** богатые карточки (иконки/бейджи/перенос текста), инлайн-правка, a11y; CSS-тема.
- **−** синхронизация координат и трансформа; производительность на больших графах;
  экспорт в SVG требует отдельного пути.

### Вариант C — canvas/WebGL (konva/pixi)
Полный рендер на canvas/WebGL.
- **+** тысячи узлов плавно (актуально: у нас есть модели на ~2000 узлов).
- **−** тяжёлая зависимость (ломает «stdlib/no-deps» дух UI), нет DOM/стилей/a11y, крупный
  рерайт, экспорт SVG неявен.

### Вариант D — DSL/тема (Structurizr-подобная) для стилей
Отделить «стили/нотацию» от рендера: декларативная тема (цвета типов, иконки, формы,
статус-цвета) + рендер-движок (A или B).
- **+** кастомизация без правок кода; единый источник стилей; проще ревью.
- **−** ещё один слой; выгода проявляется вместе с A/B.

**Рекомендация:** **A + D сейчас** (быстрый прирост выразительности, без зависимостей),
**B как следующий шаг**, когда понадобится rich-редактирование карточек и сложные описания;
**C — только если** целевые графы стабильно >5–10k узлов (сейчас решаем срезами/уровнями).

## 7. Механизмы управления (паритет с IcePanel)

1. **Левая палитра `+`** (переиспользуем существующую палитру команд/инспектор): drag&drop
   типа → создание узла через gate (`/api/models/<n>/edit`); «связь в пустое место» →
   `add_edge` к новому узлу.
2. **Правая панель деталей** (расширить инспектор): status (переключатель), technology, owner,
   tags, display; правка — через gate; синхронизация во всех видах (модель-первоисточник).
3. **Remove from view ≠ Delete**: `Del` убирает узел **из текущего вида** (view-only;
   хранится в раскладке/виде, в модель не идёт), «Delete from model» — через gate с
   referential actions (уже есть) и списком последствий.
4. **Dependencies focus**: режим «зависимости узла» — строим срез по входящим/исходящим
   связям (переиспользуем `slice`/`graph_view`).
5. **Flows**: оверлей-режим, нумерующий путь по связям (переиспользуем тип ребра/описание;
   анимация шагов — по клику).
6. **Tags/perspectives**: оверлей-перспектива (близко к нашим аспектам/overlay).
7. **Drafting (current↔future)**: status-цвета + оверлей target↔result (переиспользуем
   `graphdiff` из R11/приёмки).

## 8. План внедрения (тесты-first)

- **V1 (A+D):** node card (иконка+technology+display+status), connector-подписи, статус-цвета,
  тема-токены, спрайт иконок → тесты структуры SVG (карточка, бейдж, подпись связи).
- **V2 (interactions):** левая палитра drag&drop; «связь в пустое место»; правая панель деталей
  (status/technology/owner/tags); remove-from-view vs delete → тесты через gate.
- **V3 (views):** Dependencies-focus, Flows-оверлей, Tags-оверлей, current↔future.
- **V4 (B, при необходимости):** HTML-карточки с инлайн-правкой; перф на больших графах.
- Каждый шаг — обновление релиза/ADR, `bash tests/run_e2e.sh` зелёный.

## 9. Риски

- **Перф на больших графах** (≈2000 узлов): решать срезом/уровнем/виртуализацией; канвас — крайняя мера.
- **Иконки**: держать inline-спрайт (Simple Icons), чтобы не тянуть зависимости и сохранить self-contained.
- **Инлайн-правка rich-карточек**: ведёт к варианту B (координатная синхронизация).
- **Экспорт SVG**: вариант A бесплатен; B/C требуют отдельного пути выгрузки.

## 10. Источники
- IcePanel docs: Modelling, Model objects view, Groups, Diagramming, Dependencies view,
  Flows, Tags, Drafts, Hotkeys — <https://docs.icepanel.io/sitemap.md>.
- IcePanel product overview — <https://icepanel.io/>.
