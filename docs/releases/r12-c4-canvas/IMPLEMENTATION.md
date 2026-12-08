# R12 · Реализация (C4 на canvas)

> Связанные: [`ARCHITECTURE.md`](ARCHITECTURE.md), [`NOTES.md`](NOTES.md).

## 1. Что меняется
- **Новый модуль `frontend/render2d.js`** (подключается `<script>` в `index.html`):
  - камера (pan/zoom), `toWorld/toScreen`, hit-testing;
  - отрисовка карточек: `C4_KIND`-форма + иконка (глиф/спрайт), имя, `technology · type`,
    `display`, status-бейдж; границы (`boundary`); связи со стрелкой и подписью;
  - режимы-оверлеи: `dependencies` (focus), `flows` (нумерация шагов), `tags` (перспектива);
  - экспорт состояния камеры/выбора во внешний API (`window.C4Canvas`).
- **`frontend/app.js`**: `state.renderer` (`svg|canvas`), кнопка `#renderer-toggle`,
  синхронизация: клик по карточке → инспектор/правая панель; drag карточки → сохранение
  раскладки; `Del` → remove-from-view; add/edge → gate. **a11y-зеркало** `#canvas-mirror`
  (скрытый список узлов/рёбер) обновляется при рендере — для доступности и тестов.
- **`frontend/index.html`**: контейнер `#canvas2d` (canvas) рядом с `#canvas` (svg),
  `#canvas-mirror`, кнопка переключения.
- **`frontend/style.css`**: тема-токены статусов/иконок, стили canvas-контейнера и зеркала.

## 2. Данные
Опциональные поля узла `technology`, `status` (`live|future|deprecated|removed`), `owner`,
`tags[]`, `display` — терпимы валидатором, сохраняются канонизацией и отображаются при наличии.

## 3. Тесты (тесты-first)
- Браузер `R12`:
  - переключатель включает canvas-рендер (`#canvas2d` видим), svg скрывается, и обратно;
  - **a11y-зеркало** `#canvas-mirror` содержит узлы/рёбра текущего уровня (детерминированно);
  - клик по карточке (через `window.C4Canvas.hitTest` или координаты) выбирает элемент → инспектор;
  - смена уровня/среза/зума обновляет зеркало;
  - `Del` в режиме canvas убирает узел из вида (в модель не идёт), «delete from model» — через gate.
- Все прежние SVG-тесты остаются зелёными (svg по умолчанию).

## 4. Этапы
- **V1** — переключатель + canvas-карточки/связи/границы + a11y-зеркало + выбор/зум/панорама.
- **V2** — interactions: палитра drag&drop, «связь в пустое место», правая панель деталей,
  remove-from-view ≠ delete.
- **V3** — режимы Dependencies / Flows / Tags; current↔future.
- **V4** — перф на больших графах (батчинг/виртуализация); при необходимости — WebGL.

## 5. Прогресс
- **V1 — сделано:** `frontend/render2d.js` (Canvas 2D, dependency-free): карточки
  (иконка по kind, имя, `technology · type`, display, status-бейдж), связи со стрелкой и
  подписью, камера pan/zoom, hit-testing, **скрытое a11y-зеркало** `#canvas-mirror`;
  переключатель `#renderer-toggle` (`state.renderer = svg|canvas`, персистентно), рендер
  вызывается из `render()`. Покрытие: `R12 the canvas renderer draws C4 cards with an a11y mirror`,
  `R12 the renderer toggles back to SVG`. e2e: API 277/277, browser 258/258.
- **V2a — сделано:** drag карточек (сохранение раскладки), выбор→инспектор,
  `Del` = remove-from-view, двойной клик→инспектор. e2e: browser 260/260.
- **V2b — сделано:** палитра типов + поля деталей (status/technology/owner/tags) через gate.
  e2e: browser 264/264.
- **V2c — сделано:** протяжка связи → ребро / новый узел+ребро. e2e: browser 266/266.
- **V3 — сделано:** режимы dependencies/flows/tags/current↔future. e2e: browser 270/270.
- **V4 — сделано:** culling + LOD. e2e: browser 272/272. → **R12 завершён (V1–V4).**

- **V2a — сделано:** на canvas — перетаскивание карточек с сохранением раскладки
  (`state.layout.positions` → `saveLayout`), выбор кликом → правая панель (инспектор),
  `Del` = **remove-from-view** (модель не трогается), двойной клик → инспектор. Покрытие:
  `R12 a canvas card can be dragged (position saved)`, `R12 Delete removes a card from the view only`.
- **V2b — сделано:** левая **палитра типов** на холсте (клик по типу → клик по пустому
  месту создаёт узел через gate); **поля деталей** объекта в инспекторе
  (**status/technology/owner/tags**) с сохранением через gate (`update_node`). Покрытие:
  `R12 the palette selects the element type to place`, `R12 the canvas palette adds a node (through the gate)`,
  `R12 object details save through the gate`. e2e: API 277/277, browser 264/264.
- **V2c — сделано:** протяжка связи (Alt+drag) от узла к другому узлу создаёт ребро
  (`depends_on`), а к пустому месту — **новый узел + ребро** (через gate). Покрытие:
  `R12 a connection between cards creates an edge`,
  `R12 a connection to empty space creates a node and an edge`. e2e: API 277/277, browser 266/266.
- **V3 — сделано:** режимы холста (селектор `#c4-mode`): **dependencies** (подсветка окрестности
  выбранного), **flows** (нумерованные связи), **tags** (`#c4-tag` — подсветка по тегу),
  **current↔future** (подсветка future/deprecated); нерелевантное тускнеет; в a11y-зеркале —
  секции `mirror-deps`/`mirror-flow`/`mirror-emphasis`. Покрытие:
  `R12 dependencies mode highlights the focus neighbourhood`,
  `R12 flows mode numbers the connections`,
  `R12 tags mode highlights the tagged elements`,
  `R12 current↔future highlights future/deprecated elements`. e2e: API 277/277, browser 270/270.
- **V4 — сделано:** **culling** (рисуются только видимые карточки/связи) и **LOD** по зуму
  (`full` / `compact` / `dot`); `C4Canvas.state()` отдаёт `drawn`/`lod`. Покрытие:
  `R12 large graphs cull off-screen cards and use LOD`. e2e: API 277/277, browser 272/272.

## 6. Совместимость и риски
- svg-рендер остаётся дефолтом до миграции (низкий риск регрессий).
- Координатная модель (мир↔экран) и hit-testing — ключевые, покрываются тестами.
- Экспорт SVG — отдельный путь (не из canvas).
