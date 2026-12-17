# R16 · C4 в нотации Mermaid (как в документации)

> Версия: R16 (2026-12-16). Связанные: [ADR-0021](../../adr/ADR-0021-mermaid-c4-rendering.md),
> [ADR-0020](../../adr/ADR-0020-structurizr-views.md), [ADR-0017](../../adr/ADR-0017-c4-canvas-renderer.md),
> примеры диаграмм — `Arch_v4` репозитория MLScan.

## 1. Проблема

Реконструкция MLScan давала «кашу»: диаграммы не походили на аккуратные иерархические
диаграммы из документации, были два раздельных рендера (SVG + canvas), и не было ощущения
«полноценной, правильно расставленной по уровням» C4.

## 2. Что в документации MLScan

Диаграммы — это **Mermaid**: `flowchart` с `subgraph`-зонами (слои L1–L4; зоны
«Control plane» / «Unified sandbox»), плюс `sequenceDiagram` для процессов. То есть
«правильная C4-картинка» = диаграмма, разложенная движком Mermaid (dagre): один уровень,
границы-зоны, подписи-имена.

## 3. Решение (R16)

- Вендорный **Mermaid** (`frontend/vendor/mermaid.min.js`), рендер на клиенте.
- **Проекция модели в Mermaid** (`toMermaidC4`): активный C4-вид → `flowchart`:
  scope — `subgraph` (граница), `group`-зоны — вложенные `subgraph`, внешние элементы —
  снаружи, связи — стрелки с подписями, C4-классы (person/system/container/component/store).
- **Рёбра только между видимыми элементами.** Раньше ребро к элементу вне вида заставляло
  Mermaid создать узел с **сырым ключом** (`ncomponent___scan_ops_service`) — плоский список
  контейнеров превращался в поле нечитаемых прямоугольников. Теперь видятся оба конца, иначе
  ребро не рисуется.
- **Два C4-рендера:** по умолчанию — Mermaid, второй — интерактивный canvas; переключатель `▦`
  циклится **mermaid ↔ canvas** (`?renderer=mermaid|canvas`; legacy `?renderer=svg` маппится в
  `mermaid`). Пользовательский C4-SVG-режим **удалён** (R16.4): SVG остаётся только рендером
  нотаций аспектов (ER/BPMN/state/tree/table/sequence), которые рисуются в `#canvas` независимо
  от `state.renderer`. Fallthrough вида C4 на SVG-рендер убран из `render()`.
- **Класс рендера — только для вида C4.** `render()` включает `mermaid-renderer`/`canvas-renderer`
  лишь для C4 (и не включает, когда активен аспектный линз), поэтому аспектная под-вкладка
  рисуется в **видимый** SVG-канвас, а не в скрытый `.mermaid-renderer #canvas{display:none}`
  со «застывшим» C4 поверх.
- **Аспектный линз не зависит от C4-рендера (R16.4).** `render()` проверяет `state.lens` до
  C4-ветки, поэтому линз (`drawLens`) рисуется в SVG-канвас и в режимах mermaid/canvas; при
  закрытии линза-бар скрывается (`hideLensBar()`). Раньше ранний `return` C4 пропускал линз.
- a11y-зеркало (`#canvas-mirror`) перечисляет узлы/зоны/связи.
- **Дрилл System → контейнеры, а не контекст.** `drillInto` пропускает `systemContext`, чтобы
  двойной клик по System открывал его container-вид (иначе находился контекстный вид с тем же scope).
- **Безопасное удаление проекта.** Проверка «модель ещё кем-то используется» сравнивает имена
  через `_safe_name`, поэтому удаление проекта не сносит модель, на которую ссылается другой
  проект под именем, нормализующимся в тот же файл.

## 3a. Формат и масштаб

- **100 % = ширина окна, вертикальный скролл.** SVG масштабируется в ширину
  (`svg{width:100%;height:auto;max-width:none}`), а по высоте прокручивается контейнер
  (`.c4-mermaid{overflow:auto}`). Так «мега-широкий» `viewBox` (напр. 15315×595 в один ряд)
  больше не превращается в узкую полоску — высота следует за шириной окна.
- **Направление раскладки измеряется, а не угадывается.** `flowchart LR` укладывает
  изолированные узлы (плоский список контейнеров C4) в столбец, но цепочку — в один
  мега-широкий ряд. Оптимальное направление зависит от графа (два соседних вида MLScan
  требуют противоположных), поэтому рисуем LR, измеряем `viewBox` и, если LR не даёт
  вертикального скролла, перерисовываем TB — остаётся более «портретная» раскладка (`R16.2`).
- **Масштаб работает**: контролы `− / % / + / fit` и `Ctrl/⌘+колесо`; `fit` возвращает ширину окна.
- **Один источник цвета на все рендеры.** `window.C4_PALETTE` — единственная таблица
  «kind → цвет»; SVG берёт её напрямую, канвас — через `colorOf`/`typeColor`, а Mermaid
  `classDef`-заливки выводятся из неё (`_tint`/`_shade`). Один и тот же элемент больше
  не меняет цвет при переключении рендера.
- **Ограничение набора на уровне (A3).** Контрол `#c4-limit` (all/8/12/16/24) каппит элементы C4-уровня **топ-N по размеру** (число детей, затем имя), сохраняя scope-рамку и внешние — плотный уровень не превращается в «кашу».
- **Процессы → Mermaid `sequenceDiagram` (R16.3).** Вид «Processes» (mode `sequence`) рендерится Mermaid-`sequenceDiagram` (`toMermaidSequence`: участники = концы call/flow-рёбер, сообщения = рёбра, фильтр from/to) в общий host `#c4-mermaid` (тема/зум); `interface`-sequence остаётся SVG.
- **Экспорт `.mmd` / «copy mermaid» (R16.3).** Кнопка `⧉ mermaid` копирует исходник активного C4-вида в буфер и скачивает `<view>.mmd` (fallback на C4-исходник, если диаграмма ещё не отрендерена).
- **Диаграмма следует теме (R16.3).** В тёмной теме Mermaid рендерится с тёмным фоном и
  тёмными заливками/светлым текстом (`theme:"dark"` + `_shade`/`_tint`), в светлой —
  светлыми (`neutral`). Кэш SVG ключуется темой; переключение темы перерисовывает диаграмму.
- **Производительность.** `computeViews` индексирует детей один раз (не O(n·m)), в
  `toMermaidC4` — `Set` вместо `includes`; `seed.py` группирует источники по корню одним
  проходом; повторный рендер Mermaid кэшируется (`_mermaidCache`).

## 4. Покрытие тестами

- Браузер (`runMermaidC4`): `R16 the C4 view renders as a Mermaid diagram`, `R16 …zones`,
  `R16 the diagram fits the window width by default`, `R16 zoom-in scales the diagram`,
  `R16 fit restores the window width`.
- Браузер (`runMermaidC4Layout`): `R16.1 elements outside the view are not declared`,
  `R16.1 no raw-key ghost labels in the diagram`, `R16.1 a wide model scrolls vertically at 100%`,
  `R16.1 the diagram fits the window width (no sideways scroll)`, `R16.1 Ctrl+wheel zooms the diagram`,
  `R16.2 a component chain falls back to a portrait layout`, `R16.2 the fallback still fits the window width`,
  `R16.2 no raw-key ghost labels after the fallback`.
- Браузер (`runAspectRenderer`): `R16.2 the default renderer shows the Mermaid C4 diagram`,
  `R16.2 an aspect tab renders in the visible canvas, not the hidden C4 host`,
  `R16.2 returning to C4 restores the Mermaid renderer`. Аспектная под-вкладка рендерится в
  **видимый** SVG-канвас (класс `mermaid-renderer` теперь только для вида C4).
- Браузер (`runCanvasLayout`): `R16.2 drilling a System opens its container view, not its context view`.
- API: `PRJ a model shared under a normalized name survives another project's delete`
  (guard удаления сравнивает имена через `_safe_name`).
- Браузер (`runPaletteSource`): `R16.2 the kind→colour palette is a single shared source`,
  `R16.2 the Mermaid classDefs derive from the shared palette`,
  `R16.2 the canvas paints with the shared palette`.
- Браузер (`runMermaidTheme`): `R16.3 the Mermaid container fill is dark in dark mode`,
  `R16.3 the Mermaid container fill is light in light mode`.
- Браузер (`runC4Limit`): `A3 all elements are shown by default`, `A3 the per-level limit caps the elements shown`, `A3 clearing the limit restores all elements`.
- Браузер (`runMermaidSequence`): `R16.3 the process sequence renders as a Mermaid diagram`,
  `R16.3 the process sequence uses a sequenceDiagram source`, `R16.3 "copy mermaid" exports the process sequenceDiagram`.
- Браузер (`runMermaidExport`): `R16.3 the active C4 view has a Mermaid source`,
  `R16.3 "copy mermaid" exports a .mmd file`, `R16.3 the export status is reported`.
- **R16.4 — тесты C4 переведены на canvas-рендер.** После удаления C4-SVG прикладные C4-тесты
  (`runDemo`, `runAspects`, `runViews`, `runVisualEdit`, `runSliceView`, `runInspector`, `runLens`,
  `runPolish`, `runProjects`, `runCanvasLayout`, `runC4Notation`, `runSynthesis`, `runWindowsNav`,
  `runNavLayers`, `runSpread`, `runBottomPanel`, `runProjectManage`, `runSplit`, `runLive` и др.)
  загружают `?renderer=canvas` и проверяют C4 через интерактивный канвас: DOM-зеркало
  `#canvas-mirror .mirror-node`/`.mirror-boundary`, программный API `window.__c4`
  (`view/views/drill/up/select/setView`) и `window.C4Canvas` (`hitTest/layout/boundaries/state/setZoom`).
  SVG-only поведение старого C4-рендера (breadcrumb, `#lvl-up/down`, `#level-jump`, SVG-камера
  `#zoom-in/reset`, `#src-*`-фильтр на C4) больше не проверяется для C4; навигация C4 — это
  селектор видов `#c4-view` + дрилл, зум — колесо/`C4Canvas`. Нотации аспектов по-прежнему
  проверяются в `#canvas` (ER/BPMN/state/tree/table/sequence), т.к. аспекты рисуются в SVG.
- Сквозной e2e: `bash tests/run_e2e.sh` → **PASS** (API 307/307, браузер 316/316).

## 5. Дальше

- Экспорт `.dsl`/`.mmd` (кнопка «copy mermaid»).
- Процессы как `sequenceDiagram` (полностью на Mermaid).
