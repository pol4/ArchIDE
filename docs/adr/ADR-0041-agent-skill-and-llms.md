# ADR-0041: Agent Skill и `llms.txt`

- **Статус:** принято (R29, G4 п.38)
- **Дата:** 2026-12-27
- **Контекст.** Чтобы агент (Claude Code, Codex, Cursor, OpenCode, Copilot, Devin) **сам** вызывал ArchIDE,
  нужен понятный ему «вход»: краткая карта проекта и Skill с инструкциями. Опыт **Archify**/**Repomix**
  показывает два стандарта: корневой **`llms.txt`** (машиночитаемая карта) и **Skill** (`SKILL.md` с
  frontmatter). У ArchIDE уже есть MCP-сервер (ADR-0040) и HTTP API — их и надо описать.
- **Решение.**
  1. **`llms.txt`** (корень репозитория) — заголовок, суть («граф — источник истины; диаграммы — проекции»),
     точки входа (MCP-сервер `archide-poc/mcp_server.py`, ключевые HTTP-эндпоинты, UI) и ссылки на доки.
  2. **`skills/archide/SKILL.md`** — Skill с YAML-frontmatter (`name`, `description`): когда применять,
     как вызывать (MCP-инструменты `archide.*`, HTTP API), копипаст-примеры и оговорки (только чтение;
     реконструкция требует LLM/runner).
  3. Поверхность **только из документации** — рантайм не меняется.
- **Последствия.** (+) Агенты получают стандартный «вход»; MCP/HTTP уже готовы. (−) Пока один каталог
  Skill и корневой `llms.txt`; per-agent установка (`.claude/skills`, `.agents/skills`, opencode-пути)
  и публикация пакета — за рамками пункта.
- **Ссылки.** ADR-0040 (MCP-сервер), ADR-0002 (граф — источник истины), `llms.txt`,
  `skills/archide/SKILL.md`, `tests/api/test_api.py` (`G4 llms.txt …`, `G4 the archide skill …`).
