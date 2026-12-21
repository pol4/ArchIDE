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
