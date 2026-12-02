# R3 · Реализация (реконструкция, Ф3)

> Связанные: [`ARCHITECTURE.md`](ARCHITECTURE.md), [`NOTES.md`](NOTES.md).

## 1. Модули

- `backend/runner.py`: `run(...)` — оркестрация clone→collect→compress→prompt→agent→merge;
  repair-цикл; события ленты; CoverageReport.
- `backend/context.py`: сбор и бюджетирование контекста; bounded-срезы.
- `backend/compress.py`: стратегии сжатия (extract/truncate/drop).
- `backend/prompt.py`: системные/аспектные промпты.
- `backend/extract.py`: эвристики аспектов (структурные сигналы).
- `backend/aspect_pass.py`: последовательные аспектные проходы + валидация + откат.
- `backend/merge.py`: слияние код/доки, отклонения, разрешение идентичностей.
- `backend/evaluate.py`: метрики/покрытие прогона.
- `agent/core.py`: `Session` (одна непрерывная беседа), сжатие истории.

## 2. Промпты и сессия

Аспектные проходы идут в **той же сессии**; первое сообщение несёт источники, далее —
короткие «построй аспект X». Сжатие контекста при превышении бюджета.

## 3. Откат аспект-прохода

Каждый аспектный граф проходит `validate_graph`; при ошибке изменения не применяются,
в ленту пишется пропуск (например, `aspect X: +N nodes, skip (invalid)`).

## 4. Наблюдаемость

События ленты: этапы, reasoning/output, статусы, `coverage: levels … · aspects …`.
Отмена через `/api/runs/<id>/cancel`.

## 5. Тесты (примеры)

- API: многопроходность, мердж+отклонения, evidence-валидация, аспект-проходы с откатом,
  метрики покрытия.
- Браузер: лента прогона, прогресс, открытие результата.

## 6. Артефакты

Коммиты 24.10: `feat(Ф3)` aspect-aware extraction, evidence validation, identity
candidates, eval harness.
