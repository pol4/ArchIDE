# ADR-0020: Визуализация по логике Structurizr DSL (представления, а не вложенные уровни)

- **Статус:** принято (R15)
- **Дата:** 2026-12-14
- **Контекст.** R13/R14 строили группировку как **вложение всех уровней** (System ⊃ Container ⊃
  Component ⊃ Interface ⊃ Operation) в одной диаграмме, с `group`-рамками по `parent`. Это
  не соответствует C4/Structurizr: пользователь — «получилось не то» и попросил перенести
  визуализацию на логику **Structurizr DSL**. Изучил DSL: C4 рисуется **по одному уровню на
  диаграмму**; всё — «представления» (`systemLandscape`, `systemContext <sys>`, `container <sys>`,
  `component <container>`, `deployment`); `include *` работает как C4-зум (scope + напрямую
  связанные внешние элементы); рамка вокруг — это **scope-boundary** (`Boundary:SoftwareSystem`
  / `Boundary:Container`); `group` — **явная зона того же уровня** (вложенность через разделитель
  `structurizr.groupSeparator`, а не через `parent`). `autoLayout tb|bt|lr|rl`.
- **Решение (свой рендер, без внешнего сервиса).**
  1. **Модель представлений** (`frontend/app.js:computeViews`): из модели строится набор видов —
     `systemLandscape`, `systemContext <sys>` (система + связанные внешние), `container <sys>`
     (контейнеры системы + связанные внешние), `component <container>` (компоненты контейнера +
     связанные). Это правило `include *` Structurizr.
  2. **Зоны**: диаграмма показывает **один уровень**; единственная рамка — **scope вида**
     (`view.boundary`), внутрь которой попадают элементы уровня (их `parent` = scope); внешние
     элементы — снаружи. Группировка идёт **по scope вида**, а не по `parent` модели (иначе
     внешние системы, лежащие в модели под `System`, ошибочно втягивались в рамку). `group` —
     зона того же уровня (поле `group` элемента).
  3. **Навигация**: `drill(id)` входит на уровень вниз (система → container-view; контейнер →
     component-view), `↑ up` — на уровень вверх (component → container → context → landscape).
     Селектор `#c4-view` перечисляет виды.
  4. **Auto**: крупная модель открывается одним уровнем (container-view первой системы), а не
     кучей.
- **Последствия.** (+) Соответствует C4/Structurizr (один уровень, рамки-зоны), читаемо на
  реальных моделях (MLScan: container-view = контейнеры системы). (−) Модель представлений
  считается на клиенте; `group`-поле пока не заполняется извлечением (зоны появятся, когда
  в модели будет `group`); уровневый агрегатор R13 оставлен как «custom».
- **Зоны (`group`).** Элемент может нести поле `group` (subsystem / trust zone / слой);
  на виде элементы с одинаковым `group` рисуются **рамкой-зоной** внутри scope (как `group`
  в Structurizr). Поле проставляет **извлечение** (манифесты/namespace/доки); у существующей
  модели зоны до-заполняются.
- **Ссылки.** [Structurizr DSL language](https://docs.structurizr.com/dsl/language),
  [Groups](https://docs.structurizr.com/dsl/cookbook/groups/),
  [`frontend/app.js`](../../archide-poc/frontend/app.js),
  [`docs/releases/r15-structurizr-views/`](../releases/r15-structurizr-views/ARCHITECTURE.md),
  ADR-0017, ADR-0018, ADR-0019.
