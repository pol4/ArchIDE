# R15 · Визуализация по логике Structurizr DSL (представления C4)

> Версия: R15 (2026-12-14, в работе). Связанные:
> [ADR-0020](../../adr/ADR-0020-structurizr-views.md), [ADR-0017](../../adr/ADR-0017-c4-canvas-renderer.md),
> [ADR-0018](../../adr/ADR-0018-hierarchical-c4-aggregation.md), [ADR-0019](../../adr/ADR-0019-c4-boundary-grouping.md),
> [Structurizr DSL](https://docs.structurizr.com/dsl/language), [`docs/GRAPH_MODEL.md`](../../GRAPH_MODEL.md).

## 1. Проблема

R13/R14 группировали **вложением всех уровней** в одной диаграмме (System ⊃ Container ⊃ Component
⊃ Interface ⊃ Operation), а `group` брали из `parent`. Это **не** C4/Structurizr: пользователь —
«получилось не то».

## 2. Логика Structurizr DSL (что переносим)

- **Один уровень на диаграмму**: `systemLandscape`, `systemContext <sys>`, `container <sys>`,
  `component <container>`, `deployment <env>`.
- **`include *` — C4-зум**: scope + напрямую связанные внешние элементы (люди/системы).
- **Рамки (зоны)**: **scope-boundary** вокруг элементов уровня (стиль `Boundary:SoftwareSystem`/
  `Boundary:Container`); **`group`** — явная зона того же уровня (вложенность через разделитель
  `structurizr.groupSeparator`, а не `parent`).
- **Раскладка**: `autoLayout tb|bt|lr|rl`; границы = кластеры.

## 3. Решение (свой рендер)

- `computeViews(model)` — виды по правилу `include *`: landscape / context / container / component
  (+ `deployment` позже). Каждый вид: `{key, type, scope, boundary, title, elements}`.
- Диаграмма показывает **один уровень**: элементы вида + **рамка scope** (единственная граница
  уровня) + внешние элементы **снаружи** рамки. Группировка идёт **по scope вида**, а не по
  `parent` модели (иначе внешние системы, лежащие в модели под `System`, ошибочно попадали в
  рамку, а элементы уровня не размещались).
- `#c4-view` — селектор видов (виден в **обоих** рендерах, включая дефолтный SVG); `drill(id)` —
  на уровень вниз, `↑ up` — вверх (component → container → context → landscape).
- Auto: крупная модель (> `LARGE_GRAPH`) открывается одним уровнем (container-view первой
  системы). Мелкие модели — как раньше.
- **Canvas — рендер C4 по умолчанию** (живой/интерактивный, как у Structurizr): pan/zoom,
  выбор, перетаскивание, добавление, режимы. SVG остаётся для нотаций аспектов
  (sequence/ER/…). Переключатель `▦` и параметр `?renderer=svg|canvas`.
- **Зоны (`group`)**: элементы уровня с полем `group` (subsystem / trust zone / слой)
  рисуются **рамкой-зоной** внутри scope-рамки (как `group` в Structurizr); имя — в подписи,
  зеркало — `.mirror-zone`. Поле `group` проставляет **извлечение** (промпт: manifests/
  namespaces/docs); для существующей модели зоны можно до-заполнить.

## 4. Покрытие тестами (браузер)

`R15 view fixture model saved`, `R15 a view per scope…`, `R15 a container view = the scope
containers + connected externals`, `R15 the scope is drawn as a boundary around its own level`,
`R15 the a11y mirror lists the scope boundary`, `R15 drilling descends to the component view`,
`R15 "up" returns to the parent (container) view`, `R15 a big model opens one C4 level (not a heap)`.
Регресс R12/H3-зависимые тесты переведены на модель представлений.

## 5. Дальше

- **`group` из извлечения** (зоны подсистем/слайсов) — рамка внутри уровня. *(сделано)*
- **Экспорт `.dsl`** (проекция модели → Structurizr DSL) — опционально (V4).
- **Deployment-вид** (узлы/инстансы).

## 6. Фикс: удаление проекта

`delete_project` стирал только запись, а `list_projects()` **заново создавал проект из
оставшейся модели** (`models/*.json`) — проект «возрождался». Теперь удаление проекта стирает
и его данные (модель без общих ссылок, layout, прогоны), а фронтенд после удаления очищает
все формы (активная модель/C4-вид, чат, лог/активность, селекторы). Покрытие: API
`PRJ deleting a project removes it and its model (no re-migration)`; браузер
`PRJ deleting a project with a model clears the list, the model and the view`.
