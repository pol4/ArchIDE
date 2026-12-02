# R10 · Реализация (UI-редизайн) — текущая версия

> Связанные: [`ARCHITECTURE.md`](ARCHITECTURE.md), [`NOTES.md`](NOTES.md).

## 1. Изменённые модули (только фронтенд + тесты)

- `frontend/index.html`: топбар-переключатель `#ws-tabs`; консоль `#btab-{problems,diff,trace}`
  и панели `#bpane-{problems,diff,trace}`; второй пейн `#pane-b-wrap` (`#canvas-b`,
  `#split-aspect/-mode/-close`); статус-бар `#statusbar`; sequence-фильтр `#seq-filters`.
  Убраны: лента `#rail`, `#windows`, `#win_aspect`/`#win-open`.
- `frontend/app.js`:
  - `applyWorkspace/setWorkspace/wireWsTabs` — области и фильтр контекстной панели;
  - `renderProblems/fixProblems/problemFixOps/valCheck` — Problems + quick-fix через gate;
  - `refreshTrace` — диалог/feedback/аудит шлюза; `renderDiff/runDiff` — приёмка;
  - `renderSplit/wireSplit/renderNotationInto` — второй пейн; `renderSeqFilters`;
  - `updateStatusBar`; удалены оконные функции и `awinMode` (сведено к `canvasMode`).
- `frontend/style.css`: области/консоль/пейн/статус-бар/seq-filters; удалён `.awin`/`.windows`.

## 2. Публичный API

Не менялся (маршруты `/api/*`, `/sandbox/*`, `/auth/*` те же). Деплой/шлюз — без изменений.

## 3. Тесты (UX-серия)

- `tests/browser/test_ui.mjs`:
  - `UX-A` — переключатель областей и фильтр контекстной панели;
  - `UX-1` — статус-бар (счётчики/runner/agent/валидность, ресайз);
  - `UX-2` — Problems (+Fix/Alt+Enter), Trace, Diff;
  - `UX-3` — split-пейн; просмотр аспектов на канвасе (миграция Ф2.x).
- e2e: API 249/249, браузер 252/252 (`bash tests/run_e2e.sh`).

## 4. Процесс

Пошагово, каждый шаг **тесты-first** (red→green), e2e после каждого. Миграция тестов Ф2.x
с окон на канвас; `docs/RELEASES.md`/ADR синхронизированы.

## 5. Артефакты

- Коммиты 27–28.11: `115b963` (IDE-каркас/консоль/split/удаление окон), `6ed13c0` (UX-A).
- Деплой: образ `harbor.platform.local/archide/archide@sha256:c41bc2b2…` (ArgoCD rev `fc6d12f`).
