# ADR-0040: MCP-сервер (инструменты ArchIDE для агентов)

- **Статус:** принято (R28, G4 п.37)
- **Дата:** 2026-12-27
- **Контекст.** Артефакты ArchIDE полезны агентам (Cursor/Claude/Codex и др.), которые общаются по
  **Model Context Protocol**. Опыт **Repomix** (`--mcp`) показывает: репозиторий/модель стоит отдавать
  через MCP-инструменты, а не только через HTTP/UI. Транспорт MCP — **stdio**, JSON-RPC 2.0,
  без сторонних зависимостей; инструменты должны быть **безопасными** (только чтение/анализ).
- **Решение.**
  1. **`archide-poc/mcp_server.py`** — stdlib MCP-сервер поверх stdio (newline-delimited JSON-RPC 2.0):
     `initialize`, `tools/list`, `tools/call`, `ping`, уведомления без ответа. `handle(request)` —
     чистая функция (тестируемо), `main()` — stdio-цикл (для реальных агентов).
  2. **Инструменты (read-only):** `archide.list_models`, `archide.get_model`, `archide.validate`,
     `archide.review`, `archide.coverage`, `archide.guide(q)`, `archide.delta(before, after)` — поверх
     существующих модулей ядра (`model_store`, `graph_schema`, `review`, `analysis`, `guide`, `graphdiff`).
  3. **Песочница/доверие.** Инструменты **не выполняют код** и **не пишут** в репозиторий — только
     валидация/ревью/покрытие/рекомендации/дельта. Неизвестный инструмент → `isError: true`.
  4. **Запуск:** `PYTHONPATH=archide-poc python3 archide-poc/mcp_server.py` (конфиг MCP-клиента — в тексте ADR).
- **Последствия.** (+) Любой MCP-агент получает доступ к модели как к инструментам; ядро переиспользуется;
  тесты детерминированы (без сети/LLM). (−) Пока один транспорт (stdio) и read-only набор; сервер **не**
  запускает реконструкцию (это требует LLM/инфры) — отдельная задача.
- **Ссылки.** ADR-0001 (stdlib-ядро), ADR-0010 (тесты до реализации), ADR-0031 (диагностики),
  ADR-0038 (guide), ADR-0039 (delta), `archide-poc/mcp_server.py`, `tests/api/test_api.py` (`G4 mcp …`).
