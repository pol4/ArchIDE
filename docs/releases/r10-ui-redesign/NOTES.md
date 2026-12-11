# R10 · Заметки и решения (UI-редизайн) — текущая версия

- **Дата:** 2026-11-27/28 · **Фаза:** Ф9/UI · **Статус:** 🚧 в работе (текущая реализация).

## Цель
Удобная организация работы: области по задачам, аспекты в основном интерфейсе, консоль
диагностики, Report для сборки/приёмки.

## Объём (сделано)
- `UX-1` статус-бар; `UX-2` Console Problems/Diff/Trace + quick-fix; `UX-3` аспекты на
  канвасе + split, удаление плавающих окон; `UX-A` области работы и контекстная панель.

## Объём (осталось)
- `UX-B` область Reconstruct (поток прогона); `UX-C` область Design (артефакты+приёмка);
  `UX-D` область Edit (правка на элементе + problems); `UX-E` доводка (хоткеи, скриншоты).

## Принятые решения (ADR)
- [ADR-0015](../../adr/ADR-0015-workspace-ui.md) — области работы; аспекты в основном
  интерфейсе; отказ от плавающих окон.

## Свидетельства
- Коммиты 27–28.11; e2e PASS (API 249/249, browser 252/252).
- Деплой: образ `sha256:c41bc2b2…`, ArgoCD rev `fc6d12f`, ns `t-archide-app`.

## Связанные документы
- [`ARCHITECTURE.md`](ARCHITECTURE.md), [`IMPLEMENTATION.md`](IMPLEMENTATION.md),
  [`docs/RELEASES.md`](../../RELEASES.md).

## Прогресс (доп. UI)
- **Проекты:** в панели **Projects** добавлены **Close** (закрыть активный проект,
  оставив модель) и **Delete…** (удалить проект, модели сохраняются) — `DELETE /api/projects/<id>`,
  `projects.delete_project`. **Убран дублирующий селектор** проектов из панели — единый
  выбиратель в топбаре (`#project-select`); список обновляется при открытии вкладки.
  Покрытие: `PRJ a project can be deleted`, `PRJ deleting an unknown project is 404`,
  `PRJ the project pane offers close and delete`, `PRJ deleting a project removes it from the list`,
  `PRJ closing a project clears the active selection`.
- **Настройки:** `llm.max_context_chars` (Session context budget) — поле в Setup, включено в
  автосохранение (`CONFIG_FIELDS`). Покрытие: `UI-1 the session context budget is configurable in Setup`,
  `UI-1 the session context budget is saved`.
