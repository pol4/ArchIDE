# ADR-0039: Архитектурная дельта во времени (Before → Delta → After)

- **Статус:** принято (R27, G3 п.36)
- **Дата:** 2026-12-27
- **Контекст.** `graphdiff.diff` сравнивает **цель ↔ результат** (приёмка), но не отвечает на вопрос
  «что изменилось между двумя версиями модели». Опыт **Archify** (Architecture Delta: Before/Delta/After
  с машинным «receipt») показывает ценность **временного** сравнения. Реальные прогоны дают пары
  моделей (до/после), сравнение должно быть детерминированным и без LLM.
- **Решение.**
  1. **`graphdiff.delta(before, after)`** — идентичность по **id**: `added`/`removed` (по наличию id),
     `changed` (тот же id, иные `type/name/description`), `moved` (иной `parent`), плюс `edges.added/removed`
     (по `(source,type,target)`), `summary` и `verdict`. Списки отсортированы по id → детерминизм.
  2. **Receipt** — `receipt.before_sha256`/`after_sha256` (sha256 канонического JSON) — машинное
     подтверждение того, **какие** версии сравнивались.
  3. **Эндпоинт** `POST /api/delta {before, after}` (или имена `before_model`/`after_model`).
  4. **Диагностики** — коды `delta_added/removed/changed/moved` и `diagnostics.from_delta` (единый
     конверт, ADR-0031).
  5. **UI** — команда палитры «Architecture delta…» + `window.__archideDelta(before, after)`; счётчики
     в статус-баре и `window.__archideDeltaLast`.
- **Последствия.** (+) Версии моделей сравнимы и объяснимы; receipt подтверждает входы; вписывается в
  общий язык диагностик. (−) Идентичность по id (переименование без стабильного id видится как
  removed+added); трёхсторонний merge и визуальные Before/Delta/After колонки — за рамками.
- **Ссылки.** ADR-0002 (граф — источник истины), ADR-0010 (тесты до реализации), ADR-0031 (диагностики),
  `backend/graphdiff.py`, `backend/diagnostics.py`, `backend/server.py`, `frontend/app.js`,
  `docs/ROADMAP.md` (раздел G3, п. 36).
