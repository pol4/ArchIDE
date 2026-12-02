# R4 · Архитектура (редактирование и непротиворечивость, Ф4)

> Версия: R4 (2026-10-24). Связанные: [`IMPLEMENTATION.md`](IMPLEMENTATION.md), [`NOTES.md`](NOTES.md).

## 1. Назначение

Правка модели человеком и агентом с сохранением **непротиворечивости**: транзакции,
referential actions, impact, ограничения, контроль версий.

## 2. Edit gate (ядро)

```mermaid
graph LR
  Ops["operations[]"] --> Gate --> Validate{"validate_graph"}
  Validate -->|ok| Apply --> Rep["referential actions"] --> Impact --> Save
  Validate -->|err| Reject["422 + detail"]
  Apply --> Repair["auto-repair висячих ссылок"]
```

- **Операции:** `add_node`, `update_node`, `remove_node`, `add_edge`, `remove_edge`.
- **Referential actions** при удалении: `cascade` / `restrict`.
- **Impact**: что затронуто правкой (для UI перед применением).
- **Ownership + `expected_hash`**: оптимистичная блокировка (гонки).
- **Constraints**: декларативные (например, `forbid_edge`, `require_edge`).

## 3. Агентские контуры

- **Reviewer** — формальная проверка модели.
- **Reconciler** — предложение правок и применение через gate.
- **Chat editor** — правки из чата агента.
- **Custom aspects** — регистрация пользовательских аспектов.

## 4. Безопасность правок

Правка применяется только если результат валиден; иначе 422 с деталями; auto-repair
чинит висячие ссылки (если разрешено).

## 5. Границы R4

Генерация кода/метки — R5; RAG — R6.
