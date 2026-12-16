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
- **Один C4-рендер** по умолчанию — Mermaid (SVG и canvas остаются как опции:
  переключатель `▦` и `?renderer=mermaid|canvas|svg`). SVG по-прежнему рисует нотации аспектов.
- a11y-зеркало (`#canvas-mirror`) перечисляет узлы/зоны/связи.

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

## 4. Покрытие тестами

- Браузер (`runMermaidC4`): `R16 the C4 view renders as a Mermaid diagram`, `R16 …zones`,
  `R16 the diagram fits the window width by default`, `R16 zoom-in scales the diagram`,
  `R16 fit restores the window width`.
- Браузер (`runMermaidC4Layout`): `R16.1 elements outside the view are not declared`,
  `R16.1 no raw-key ghost labels in the diagram`, `R16.1 a wide model scrolls vertically at 100%`,
  `R16.1 the diagram fits the window width (no sideways scroll)`, `R16.1 Ctrl+wheel zooms the diagram`,
  `R16.2 a component chain falls back to a portrait layout`, `R16.2 the fallback still fits the window width`,
  `R16.2 no raw-key ghost labels after the fallback`.
- Сквозной e2e: `bash tests/run_e2e.sh` → **PASS** (API 306/306, браузер 304/304).

## 5. Дальше

- Экспорт `.dsl`/`.mmd` (кнопка «copy mermaid»).
- Процессы как `sequenceDiagram` (полностью на Mermaid).
