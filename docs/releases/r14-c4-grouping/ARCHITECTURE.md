# R14 · Автоматическая группировка диаграмм C4 (boundary-рамки)

> Версия: R14 (2026-12-14, ✅ завершён: G1 ✓ G2 ✓ G3 ✓ G4 ✓). Связанные:
> [ADR-0019](../../adr/ADR-0019-c4-boundary-grouping.md), [ADR-0017](../../adr/ADR-0017-c4-canvas-renderer.md),
> [ADR-0018](../../adr/ADR-0018-hierarchical-c4-aggregation.md), [`docs/GRAPH_MODEL.md`](../../GRAPH_MODEL.md).

## 1. Проблема

Canvas-рендер раскладывал узлы плоской сеткой без границ. На графе MLScan (4001 узел) уровень
«Component» показывал ~4000 карточек подряд — «всё в одной куче». В доках MLScan
(`Arch_v4`) архитектура нарисована **mermaid-подграфами** (подписанные рамки,
`subgraph CP["…"]`), т.е. группа = рамка с именем, элементы внутри, связи между рамками.

## 2. Решение (G1+G2 — сделано)

### G1 — модель групп (`backend/scope.py:groups`)

- Группа = узел с **видимыми** детьми; возвращает `{id, label, type, members, parent}` с
  вложенностью (ближайший предок-группа): `System ⊃ Container ⊃ Component`.
- Это маппинг на C4-рамки mermaid (`System_Boundary`/`Container_Boundary`/`Deployment_Node`).

### G2 — кластерный layout + рендер рамок (`frontend/render2d.js`)

- **Nested cluster layout**: дети пакуются внутри рамки родителя (title + padding), размер —
  по содержимому, сиблинги — в детерминированную сетку; рекурсия. Без dagre.
- Узел-группа рисуется **рамкой** (подпись `icon name · kind`), лист — карточкой; рамки — фоном.
- A11y-зеркало: `.mirror-boundary` (id/type/members). `window.__c4.groups()`.
- На уровне видимые элементы группируются под (возможно невидимым) родителем; дрилл-даун
  раскрывает рамку.

## 3. Покрытие тестами

- **G3 — SVG** (`frontend/app.js:drawPane`): рамки строятся по **той же** модели — видимые
  элементы группируются под (возможно скрытым) родителем; на уровне контейнер становится
  рамкой вокруг компонент. Тест `Ф2.13`, `C4: у контейнера есть граница группы`
  (assert уточнён: проверяются типы узлов, а не сырой текст).
- **G4 — уровни по типу** (`frontend/app.js:c4LevelOf`, `backend/scope.py:DEFAULT_LEVEL=9`):
  не-backbone элементы (`Interface/Operation/DataEntity/…`) — содержимое родителя и сворачиваются
  в него; уровень «Component» показывает компоненты, а не весь граф; дрилл-даун показывает
  **прямых детей** (интерфейсы/операции) шаг за шагом.
- API: `G4 aspect nodes roll up into their backbone owner`, `G1 groups…` (2),
  `H4 aggregation metrics…`, `H1…`, `H2…`.
- Браузер: `G2 C4 boundary boxes…`, `G2 the a11y mirror…`, `G2 a level view groups…`,
  `G4 a level view shows the backbone…`, `G4 drilling into a component reaches its interfaces`,
  `R14 a big model opens at the Container level, not a heap`,
  `R14 the SVG also opens a big model at the top levels, not all nodes`;
  регресс R12/H3/Ф2.13 зелёный.
- **Auto-уровень**: модель больше 300 узлов открывается на уровне **Container** в обоих
  рендерах (`autoLevel`), поэтому MLScan (4001 узел) виден сразу как C4-диаграмма, а не куча;
  явно выбранный уровень/дрилл и мелкие модели — без изменений.
- Сквозной e2e: `bash tests/run_e2e.sh` → **PASS** (API 304/304, браузер 291/291).

## 4. Дальше

- Проекция диаграмм в **текст** (mermaid/Structurizr) на той же модели групп — экспорт C4.
