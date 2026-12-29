# ADR — журнал архитектурных решений ArchIDE

Формат: **ADR-NNNN: заголовок** — `Контекст → Решение → Последствия → Ссылки`.
Нумеруем последовательно; решение не удаляем, а помечаем «заменено ADR-MMMM».

| ADR | Решение | Статус |
|---|---|---|
| [0001](ADR-0001-stdlib-core.md) | Ядро — стандартная библиотека Python; FastAPI/openai/docker опциональны | принято |
| [0002](ADR-0002-model-as-source-of-truth.md) | Модель — первоисточник, представления — проекции | принято |
| [0003](ADR-0003-closed-metamodel.md) | Закрытая метамодель и схемы аспектов — единый источник | принято |
| [0004](ADR-0004-aspects-as-projections.md) | Аспекты — ортогональные проекции, не слои; мультиаспект | принято |
| [0005](ADR-0005-sandbox-protocol.md) | Песочница через протокол без bind-mount; ключ инференса вне контейнера | принято |
| [0006](ADR-0006-llm-gateway-lease.md) | LLM-шлюз: lease-токены, квоты, аудит | принято |
| [0007](ADR-0007-agent-manifest.md) | Реестр агентов как плагин-манифест (`data/agents.json`) | принято |
| [0008](ADR-0008-deterministic-test-mode.md) | Детерминированный режим `mock`/`local` для тестов | принято |
| [0009](ADR-0009-canonical-serialization.md) | Каноническая сериализация + sha256-хэш модели | принято |
| [0010](ADR-0010-tests-before-implementation.md) | Тесты до реализации; сквозной e2e — обязательный гейт | принято |
| [0011](ADR-0011-edit-gate.md) | Правка через gate: referential actions, impact, ownership | принято |
| [0012](ADR-0012-acceptance-graph-diff.md) | Приёмка через graph-diff + конформанс-метки | принято |
| [0013](ADR-0013-rag-and-verification.md) | RAG: маркированные чанки и «Answer to verify» | принято |
| [0014](ADR-0014-gitops-deploy-farm.md) | Деплой на `farm`: GitOps/ArgoCD, дигест-образы, тенант | принято |
| [0015](ADR-0015-workspace-ui.md) | Области работы (UX-A) и аспекты в основном интерфейсе | принято |
| [0016](ADR-0016-agentic-aci-harness.md) | Внутренний агент — ACI-харнесс и инкрементальные правки графа | принято (план R11) |
| [0017](ADR-0017-c4-canvas-renderer.md) | C4-визуализация на canvas (новый рендер, переключатель, a11y-зеркало) | принято (R12) |
| [0018](ADR-0018-hierarchical-c4-aggregation.md) | Иерархическая агрегация C4: анализ scope-ами, а не всем графом | принято (R13) |
| [0019](ADR-0019-c4-boundary-grouping.md) | Автоматическая группировка C4: boundary-рамки по иерархии | принято (R14, G1+G2) |
| [0020](ADR-0020-structurizr-views.md) | Визуализация по логике Structurizr DSL: представления (один уровень) + scope-рамки + зоны | принято (R15) |
| [0021](ADR-0021-mermaid-c4-rendering.md) | C4-диаграммы через Mermaid (flowchart + subgraph), как в документации | принято (R16) |
| [0022](ADR-0022-graph-projections-and-intent-edits.md) | Диаграммы — проекции графа; правки — инструкцией/агентом через edit gate | принято (R17.1) |
| [0023](ADR-0023-relationships-from-deployment-artifacts.md) | Достоверные межсервисные связи — из стандартных артефактов деплоя (evidence, резолвер) | принято (R18) |
| [0024](ADR-0024-graphrag.md) | GraphRAG — документы как проекции графа (привязка чанков к узлам, гибридный retrieval, кириллица+ID) | принято (R19) |
| [0025](ADR-0025-context-selection-and-secret-safety.md) | Выбор файлов контекста и защита от секретов (приоритет игноров, secretlint-детектор, «структура — первой») | принято (R20, G1) |
| [0026](ADR-0026-context-tokens-and-budget.md) | Токены контекста и бюджет (приближённый токенизатор, дерево токенов, warn/fail по бюджету) | принято (R20, G1) |
| [0027](ADR-0027-git-aware-file-priority.md) | Git-осознанный выбор файлов (приоритет недавно изменённых файлов) | принято (R20, G1) |
| [0028](ADR-0028-input-processors.md) | Input-процессоры «паттерн → команда» (Helm/документы; off по умолчанию; timeout/onError) | принято (R20, G1) |
| [0029](ADR-0029-remote-repo-trust.md) | Не доверять ignore-файлам удалённого репозитория (opt-in + sha256-пин) | принято (R20, G1) |
| [0030](ADR-0030-atomic-delivery-and-receipt.md) | Атомарная доставка артефактов и sha256-receipt (last-good сохраняется) | принято (R21, G2) |
| [0031](ADR-0031-machine-readable-diagnostics.md) | Машинночитаемые диагностики `{code, severity, subject, evidence, supported_fixes}` со стабильными кодами | принято (R21, G2) |
| [0032](ADR-0032-layout-quality-gates.md) | Гейты качества раскладки SVG-C4 (`layoutAudit`, стабильные layout-коды) | принято (R21, G2) |
| [0033](ADR-0033-layout-ir.md) | Layout IR: стабильные авторские координаты и маршруты (`positions` + `routes`) | принято (R21, G2) |
| [0034](ADR-0034-deep-links.md) | Deep links: состояние вида в URL (`#level`/`#focus`/`#reach`/`#route`) | принято (R22, G3) |
| [0035](ADR-0035-diagram-visual-language.md) | Визуальный язык диаграмм (Archify-стиль: темы, пресеты, node-cards, chevron-рёбра) — V1 | принято (R23, V1) |
| [0036](ADR-0036-diagram-export-and-share-card.md) | Экспорт диаграмм SVG/PNG/WebP и share-card 1200×630 | принято (R24, G3 п.33) |
| [0037](ADR-0037-story-presentation.md) | Story / режим презентации диаграммы (авто-тур, подписи, таймлайн) | принято (R25, G3 п.34) |
| [0038](ADR-0038-guide-recommender.md) | `guide`: рекомендатель аспекта/диаграммы по вопросу (детерминированный) | принято (R26, G3 п.35) |
| [0039](ADR-0039-architecture-delta.md) | Архитектурная дельта во времени (Before → Delta → After, receipt) | принято (R27, G3 п.36) |
| [0040](ADR-0040-mcp-server.md) | MCP-сервер (stdio JSON-RPC): read-only инструменты ArchIDE для агентов | принято (R28, G4 п.37) |
| [0041](ADR-0041-agent-skill-and-llms.md) | Agent Skill (`skills/archide/SKILL.md`) и `llms.txt` — вход для агентов | принято (R29, G4 п.38) |
| [0042](ADR-0042-github-action-drift-guard.md) | GitHub Action drift-guard (`ci_drift.py` + composite action, `fail-on-drift`) | принято (R30, G4 п.39) |
| [0043](ADR-0043-property-based-core-tests.md) | Property-based тесты ядра (инварианты normalize/hash/slice/validate) | принято (R31, G5 п.40) |
| [0044](ADR-0044-reconstruction-benchmarks.md) | Бенчмарки реконструкции (покрытие, edge-fidelity, токены/время) | принято (R32, G5 п.41) |
| [0045](ADR-0045-lint-rules-and-limits.md) | Линт-правила и лимиты (секреты, размер файла, длина) | принято (R33, G5 п.42) |
| [0046](ADR-0046-reconstruction-robustness.md) | Устойчивость реконструкции (канонизация типов, толерантный JSON, salvage аспектов) | принято (R34) |
