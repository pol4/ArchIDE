# ADR-0035: Визуальный язык диаграмм (адаптация Archify, V1)

- **Статус:** принято (R23, V1)
- **Дата:** 2026-12-27
- **Контекст.** C4-SVG был плоским: один стиль, серые «изгибные» рёбра без chevron/pills,
  без тем и пресетов — визуально слабее референса. **Archify** (`tt-a1i/archify`, Apache-2.0)
  задаёт выразительный язык: **темы + 8 пресетов**, kind-палитра, node-cards, ортогональные
  рёбра с open-chevron, label-pills, зоны с подписями, видимое поле (сетка/точки), share-card/экспорт.
  Изучены его `viewer/css/01-theme.css…`, `DESIGN.md`, `SKILL.md`, схемы и рендерер-модули.
- **Решение (V1 — фундамент).**
  1. **Пресеты × тема.** `state.preset ∈ {classic, blueprint, sketch}` и `state.theme ∈ {dark, light}`
     (переключатели в тулбаре + `window.__archideSetTheme/SetPreset`, персист в localStorage).
     `applyDiagramTheme()` ставит `data-theme`/`data-preset` и токены поля (`--dg-bg/-grid/-arrow/-pill`).
  2. **Kind-палитра.** `DIAGRAM_PALETTES[preset][theme]` — единая таблица kind→{fill,text} +
     цвет рёбер; `C4_PALETTE` — канонический базис (его читают и SVG-рендер, и Mermaid-classDef).
     **По умолчанию палитра обновлена** на современный вид (blue/sky/violet + карточки с тенью),
     поэтому новый стиль виден сразу, без переключения пресета; `blueprint`/`sketch` — альтернативы.
     `diagramPalette(kind)`/`diagramStyle()`/`presetRadius()`.
  3. **Node-cards:** скругление по пресету (`classic 7`, `blueprint 2`, `sketch 12`), заливка/текст
     по kind и мягкая **тень** (SVG-фильтр `card-shadow`, `feDropShadow`) — карточки читаются объёмно.
  4. **Рёбра:** **open-chevron** наконечник (вместо залитого треугольника; marker colour = edge);
     **label-pill** с полным радиусом и токенами фона/обводки.
  5. **Поле диаграммы:** точки (classic), сетка (blueprint), точки-крупнее (sketch) — через CSS-токены.
- **Последствия.** (+) Диаграмма заметно опрятнее и нагляднее; темы/пресеты переключаются и
  запоминаются; палитра — один источник. (−) Это **фундамент**: Mermaid-рендер глубоко не рестайлится
  (красота — в собственном SVG), share-card/экспорт (G3 п.33) и story (п.34) — отдельными шагами;
  рукописные пресеты — стилизация, не «wobble»-геометрия.
- **Ссылки.** ADR-0002 (диаграмма — проекция графа), ADR-0010 (тесты до реализации),
  ADR-0032 (layout-гейты), `frontend/app.js`, `frontend/style.css`, `frontend/index.html`,
  `tests/browser/test_ui.mjs` (`V1 …`).
