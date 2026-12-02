# R4 · Заметки и решения (редактирование, Ф4)

- **Дата:** 2026-10-24 · **Фаза:** Ф4 · **Статус:** ✅.

## Цель
Правка модели с авто-непротиворечивостью (human-in-the-loop и агент).

## Объём
- Транзакции/gate; referential actions; impact/auto-repair; ограничения;
  ownership/конкурентность; reviewer/reconciler; чатовый редактор; кастомные аспекты.

## Принятые решения (ADR)
- [ADR-0011](../../adr/ADR-0011-edit-gate.md) — правка только через gate.

## Свидетельства
- Коммиты 24.10 (Ф4.1–Ф4.10).
- Код: `backend/{edit,constraints,review}.py`; UI правок.

## Связанные документы
- [`ARCHITECTURE.md`](ARCHITECTURE.md), [`IMPLEMENTATION.md`](IMPLEMENTATION.md).
