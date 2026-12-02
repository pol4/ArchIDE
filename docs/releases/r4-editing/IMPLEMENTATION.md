# R4 · Реализация (редактирование и непротиворечивость, Ф4)

> Связанные: [`ARCHITECTURE.md`](ARCHITECTURE.md), [`NOTES.md`](NOTES.md).

## 1. Модули

- `backend/edit.py`: `apply_operations(graph, operations, auto_repair)`; referential
  actions; impact; проверка `expected_hash`; транзакционность.
- `backend/constraints.py`: `evaluate(graph)` — декларативные ограничения, нарушения.
- `backend/review.py`: агентский reviewer и reconciler.

## 2. Эндпоинты

- `POST /api/models/<name>/edit` — `{operations, expected_hash?, auto_repair}` → модель или 422.
- `POST /api/models/<name>/review` — разбор моделью (агент).
- `POST /api/models/<name>/reconcile` — предложение/применение правок.
- `POST /api/models/<name>/validate` — формальная проверка + нарушения ограничений.

## 3. UI

- Инспектор элемента: rename/delete/link/create-child; каскады и impact в диалоге.
- «Проблемы/валидация» показывает нарушения ограничений и ошибки.
- Чатовый редактор: агент предлагает правки, применяются через gate.

## 4. Кастомные аспекты

Регистрация аспекта (схема: типы/связи/родители) → в валидаторе и нотациях.

## 5. Тесты (примеры)

- API: `Ф4.1` edit/gate; `Ф4.2` cascade/restrict; `Ф4.3` impact/auto-repair;
  `Ф4.4` constraints/validate; `Ф4.5` ownership/конфликт; `Ф4.9` review; `Ф4.10` reconcile.
- Браузер: `Ф4.6` визуальная правка; `Ф4.7` правка из чата; `Ф4.8` кастомный аспект;
  превью документа; история промптов.

## 6. Артефакты

Коммиты 24.10: `feat(Ф4.1-Ф4.3)`, `feat(Ф4.4/Ф4.5)`, `feat(Ф4.6)`, `feat(Ф4.6b)`,
`feat(Ф4.7/Ф4.8)`, `feat(Ф4.9/Ф4.10)`.
