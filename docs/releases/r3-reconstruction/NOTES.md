# R3 · Заметки и решения (реконструкция, Ф3)

- **Дата:** 2026-10-24 · **Фаза:** Ф3 · **Статус:** ✅.

## Цель
Полная реконструкция из кода и документации с валидацией обоих источников.

## Объём
- Многопроходность; аспект-осознанное извлечение; evidence; разрешение идентичностей;
  аспектные проходы + непрерывная сессия; метрики/покрытие.

## Принятые решения (ADR)
- [ADR-0008](../../adr/ADR-0008-deterministic-test-mode.md) — детерминированный режим
  тестов (нужен для воспроизводимости прогонов в CI).

## Свидетельства
- Коммиты 24.10: `feat(Ф3): aspect-aware extraction, evidence validation, identity
  candidates, eval harness`.
- Код: `backend/{runner,context,compress,prompt,extract,aspect_pass,merge,evaluate}.py`.

## Связанные документы
- [`ARCHITECTURE.md`](ARCHITECTURE.md), [`IMPLEMENTATION.md`](IMPLEMENTATION.md).
