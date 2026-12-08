# R12 · Архитектура (C4-визуализация на canvas)

> Версия: R12 (2026-12-08, план/в работе). Связанные: [`IMPLEMENTATION.md`](IMPLEMENTATION.md),
> [`NOTES.md`](NOTES.md), [`../../ICEPANEL_C4_VISUAL.md`](../../ICEPANEL_C4_VISUAL.md),
> [ADR-0017](../../adr/ADR-0017-c4-canvas-renderer.md).

## 1. Назначение
Дать C4-визуализацию уровня IcePanel (иконки, technology, display, status-бейджи, богатые
взаимодействия, масштабируемость) через **собственный canvas-рендер** (без внешних
зависимостей), сохранив текущий SVG-рендер до завершения миграции.

## 2. Ключевые решения
- **Canvas 2D + камера** (pan/zoom), hit-testing по мировым координатам; при росте — WebGL.
- **Dependency-free** (сохраняем self-contained/no-build дух UI).
- **Переключатель рендера** `state.renderer = svg|canvas` (svg по умолчанию до миграции).
- **a11y-зеркало DOM** вдоль canvas (список узлов/рёбер) — доступность и тесты.
- **Опциональные поля узла** `technology/status/owner/tags/display` (терпимы; рендерятся при наличии).

## 3. Примитивы
```
карточка: [icon] Name   (badge)      связи: путь + стрелка + подпись(type/technology)
          technology · type          границы: фон + заголовок (контейнеры/deployment)
          display (опц.)             режимы: dependencies-focus · flows · tags-оверлей
```
Форма по `C4_KIND`; иконки — inline-спрайт/глифы; цвета — тема-токены; статус-цвета
(live/future/deprecated/removed).

## 4. Взаимодействия (паритет с IcePanel)
- зум колесом + панорама; выбор (клик) → правая панель деталей;
- перетаскивание карточек (сохранение раскладки в модель-раскладку);
- левая палитра `+` c drag&drop; «связь в пустое место → новый объект»;
- `Del` — **remove-from-view** (view-only ≠ удаление из модели); «delete from model» — через gate;
- режимы **Dependencies / Flows / Tags**; current↔future (status-цвета + `graphdiff`).

## 5. Слои и совместимость
- `frontend/render2d.js` — canvas-рендер (карточки/связи/границы, камера, hit-test, оверлеи).
- `frontend/app.js` — оркестрация: `state.renderer`, переключатель, синхронизация выбора/деталей,
  a11y-зеркало, проброс в инструменты (add/remove/edge) через gate.
- SVG-рендер сохраняется (default) до миграции тестов; переключение — тулбар-кнопка.

## 6. Границы релиза
- Экспорт SVG — отдельный путь из модели (не из canvas).
- Полный WebGL — только при подтверждённой необходимости (>5–10k узлов).
