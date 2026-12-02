# R5 · Заметки и решения (генерация, Ф5)

- **Дата:** 2026-10-24 · **Фаза:** Ф5 · **Статус:** ✅.

## Цель
Генерация кода/артефактов из модели и объективная приёмка.

## Объём
- Артефакты (OpenAPI/DDL/скелеты), work package, метки трассируемости, конформанс,
  матрица покрытия, кодогенерация, graph-diff, handoff.

## Принятые решения (ADR)
- [ADR-0012](../../adr/ADR-0012-acceptance-graph-diff.md) — приёмка через graph-diff + метки.

## Свидетельства
- Коммиты 24.10 (Ф5, Ф7.3b/Ф7.6).
- Код: `backend/{generate,templates,markers,graphdiff,codegen,handoff}.py`.

## Связанные документы
- [`ARCHITECTURE.md`](ARCHITECTURE.md), [`IMPLEMENTATION.md`](IMPLEMENTATION.md).
