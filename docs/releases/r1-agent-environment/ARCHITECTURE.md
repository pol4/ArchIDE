# R1 · Архитектура (среда агентов, Ф1)

> Версия: R1 (2026-10-24). Связанные: [`IMPLEMENTATION.md`](IMPLEMENTATION.md), [`NOTES.md`](NOTES.md).

## 1. Назначение

Превратить PoC-запуск агента в **надёжную, расширяемую и наблюдаемую** среду:
изоляция песочницы, шлюз с квотами, персистентные запуски, менеджмент тома.

## 2. Контекст

```mermaid
graph TB
  UI --> API["REST /api/*"]
  API --> Runs["Запуски (records, лента)"]
  API --> Agents["Реестр агентов (manifest)"]
  Runs --> SBX["Sandbox-провайдер (job/session)"]
  SBX --> C["Контейнер-агент (hardened)"]
  C -->|lease| GW["LLM-шлюз (quota/audit)"]
  GW --> LLM[(LLM)]
  SBX --> Vol["Общий том (scratch + shared)"]
```

## 3. Компоненты

| Компонент | Ответственность |
|---|---|
| `backend/agents.py` | реестр как **плагин-манифест** (`data/agents.json`), выбор адаптера, ресурсы |
| `backend/sandbox.py` | провайдер песочницы: job/session-store, long-poll, лимиты |
| `backend/gateway.py` | **lease-токены** (TTL/квота), подстановка ключа, аудит запросов |
| `backend/runs.py` | персистентные **run-записи** (события, статусы, отмена, restart-safe) |
| `backend/runtime.py` | контекст исполнения: пути, PUBLIC_BASE/LOCAL_BASE для контейнера |
| `agent/sandbox.py` | entrypoint в контейнере (long-poll сессии) |

## 4. Ключевые решения уровня данных

- **Манифест агента**: `{id, kind, image, entrypoint, capabilities, limits, requires_docker}`.
- **Run-запись**: `{id, repo, agent, status, events[], meta}` в `data/runs/`.
- **Lease**: токен + роль + лимиты + срок; аудит — без ключа (хэши/метаданные).
- **Том**: `shared/` (исходники/артефакты) и `scratch/` (временное) + GC.

## 5. Изоляция

Контейнер: non-root, `--read-only` + tmpfs, `--cap-drop ALL`, лимиты cpu/mem/pids,
сеть только к шлюзу. **Без bind-mount** — обмен через протокол (ADR-0005).

## 6. Поток прогона

`POST /api/reconstruct` → создать run → поднять/переиспользовать сессию → шаги агента
через sandbox → события в ленту → отмена `POST /api/runs/<id>/cancel`.
Ключ LLM: агент → шлюз по lease → шлюз → LLM.

## 7. Границы R1

Модель как редактор ещё нет; аспекты не развиты; метки/конформанс — позже.
