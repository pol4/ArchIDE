# R1 · Реализация (среда агентов, Ф1)

> Связанные: [`ARCHITECTURE.md`](ARCHITECTURE.md), [`NOTES.md`](NOTES.md).

## 1. Модули и ключевые функции

- `backend/agents.py`: `ensure_manifest()`, чтение `data/agents.json`, выбор адаптера
  (`builtin` vs CLI), проверка `requires_docker`.
- `backend/sandbox.py`: очередь `jobs`/`sessions`; `enqueue_job`, `poll_job`,
  `complete_job`; лимиты и TTL.
- `backend/gateway.py`: `ensure_token(config)`, `issue_lease(agent, limits)`,
  `resolve(key)` при проксировании, `record(audit)`.
- `backend/runs.py`: `create_run`, `append_event`, `snapshot(since)`, `cancel_run`,
  чтение после рестарта.
- `backend/runtime.py`: `PUBLIC_BASE` (для контейнера через `host.docker.internal`),
  `LOCAL_BASE` (in-process runner).
- `agent/sandbox.py`: цикл long-poll → выполнить шаг → POST результат.

## 2. Хранилище

```
data/
  agents.json          манифест агентов
  runs/<id>.json       run-записи (события, статус)
  gateway/audit.jsonl  хвост аудита шлюза (без ключей)
  volume/shared|scratch
```

## 3. Настройки (`/api/config`)

`agent.runner` (`docker|local`), `agent.name/mount/limits/images`, `gateway.token/quota/ttl`,
`context` (бюджет/сжатие). UI фильтрует агентов по runner.

## 4. Протокол песочницы (эндпоинты)

- `GET  /sandbox/jobs?session=<id>` — long-poll выдачи задачи.
- `POST /sandbox/result` — результат шага (граф/лог/статус).
- `POST /sandbox/gateway` — прокси к LLM по lease (альтернативный путь).

## 5. Тесты

- API: реестр/манифест, лимиты/отмена, аудит (ключ не утекает), run-записи переживают
  рестарт, менеджмент тома/GC.
- Детерминизм: `runner=local`, стаб-docker (`tests/stub/docker`).

## 6. Артефакты

Коммиты Ф1.3–Ф1.5 (24.10): leases/audit/quota, persistent runs, volume scratch/GC.
