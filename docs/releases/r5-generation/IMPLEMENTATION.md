# R5 · Реализация (генерация и валидация кода, Ф5)

> Связанные: [`ARCHITECTURE.md`](ARCHITECTURE.md), [`NOTES.md`](NOTES.md).

## 1. Модули

- `backend/generate.py`: генерация артефактов из модели (OpenAPI/DDL/схемы/скелеты).
- `backend/templates.py`: шаблоны артефактов.
- `backend/markers.py`: встраивание/извлечение меток трассируемости; конформанс.
- `backend/graphdiff.py`: `diff(target, result)` → вердикт/покрытие/расхождения.
- `backend/codegen.py`: кодогенерация (llm/cli), сборка репозитория.
- `backend/handoff.py`: пакет передачи для внешнего агента.

## 2. Эндпоинты

- `POST /api/models/<name>/artifacts` (OpenAPI/DDL/skeleton).
- `POST /api/models/<name>/conformance` (маркеры/покрытие).
- `POST /api/models/<name>/coverage-matrix`.
- `POST /api/graphdiff` (`target_model`, `result_model`, `scope?`).
- `POST /api/models/<name>/codegen` (режим llm/cli) + handoff.

## 3. UI

- Генерация и покрытие; артефакты и матрица; приёмка (вкладка Diff); handoff (download).

## 4. Тесты (примеры)

- API: `Ф5.1` генерация артефактов (OpenAPI/DDL), `Ф5.4` матрица покрытия и конформанс,
  `Ф8.3b` вердикт по покрытию требований, graphdiff ok/gaps.
- Браузер: артефакты и покрытие (теперь в Report, см. R10).

## 5. Артефакты

Коммиты 24.10: `feat(Ф5): artifact generation, work packages, trace markers,
conformance`; `feat(Ф7.3b/Ф7.6)` content-bound markers.
