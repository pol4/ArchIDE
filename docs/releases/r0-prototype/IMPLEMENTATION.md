# R0 · Реализация (прототип, Ф0)

> Связанные: [`ARCHITECTURE.md`](ARCHITECTURE.md), [`NOTES.md`](NOTES.md).

## 1. Раскладка кода

```
archide-poc/
  server.py                 stdlib HTTP: маршруты + sandbox + gateway + статика
  backend/
    agents.py               реестр/запуск агентов
    sandbox.py              job/session-store
    gateway.py              lease-токены + подстановка ключа + аудит
    runner.py               конвейер прогона
    model_store.py          сохранение/загрузка модели
    metamodel.py            типы узлов/рёбер
    graph_schema.py         validate_graph(...)
    merge.py                слияние + отклонения
    context.py/compress.py/prompt.py   подготовка контекста и промпта
  agent/
    core.py                 сборка сообщений, парсинг JSON-ответа, validate
    sandbox.py              entrypoint в контейнере (long-poll)
  frontend/
    index.html, app.js, style.css   SVG-рендер C4
```

## 2. Маршруты `server.py` (do_GET/POST/PUT/DELETE)

- UI/статика: `/`, `/app.js`, `/style.css`, `/demo.json`.
- Модели: `GET/PUT /api/models[/<name>]`.
- Реконструкция/прогон: `POST /api/reconstruct`, `GET /api/runs/<id>`.
- Агенты/настройки: `GET /api/agents`, `GET/PUT /api/config`.
- Sandbox: `GET /sandbox/jobs` (long-poll), `POST /sandbox/...` (результат/статус).
- Шлюз: `GET /api/gateway`, прокси к LLM с подстановкой ключа.
- Валидация: `POST /api/validate`.

Маршрутизация — regex-матчинг по `self.path` в `do_GET/do_POST/...`.

## 3. Ключевые функции

- `runner.run(...)` — оркестрация прогона и repair; пишет события в ленту.
- `graph_schema.validate_graph(graph)` — инварианты: якоря, родители, containment.
- `agent.core` — `build_messages`, `parse_graph`, зеркальный `validate_graph`
  (в контейнер `backend` не импортируется, чтобы не тянуть лишнее).
- `gateway.ensure_token(config)` — гарантирует наличие токена шлюза при старте.
- `model_store` — атомарная запись модели.

## 4. Протокол песочницы

Агент в контейнере не имеет доступа к хосту, кроме HTTP:
1. Контейнер long-poll'ит `/sandbox/jobs`.
2. Хост кладёт job (сообщение/шаг) в очередь сессии.
3. Агент выполняет, возвращает результат (граф/лог) в `/sandbox/...`.
Ключ LLM агенту не выдаётся; он вызывает шлюз по lease.

## 5. Фронтенд

- `app.js`: `state` (graph, focus, levelsUp/Down), `render()` рисует **один уровень**
  C4 в `#canvas` (SVG), крошки, zoom, фильтр источников (all/code/docs).
- Без сборки: один файл JS + self-contained SVG.

## 6. Тесты

С этого релиза вводится правило «тесты до реализации» (см. ADR-0010). Первые suites —
API (`tests/api/test_api.py`) и браузер (`tests/browser/test_ui.mjs`) + `run_e2e.sh`
(детерминированно: mock/local, стаб-docker, изолированный конфиг).

## 7. Артефакты релиза

- Коммиты `f323a4e`…`9c7025f`, `07354fd` (23.10).
- Документы: стартовая концепция и роадмап (позже вынесены/переработаны).
