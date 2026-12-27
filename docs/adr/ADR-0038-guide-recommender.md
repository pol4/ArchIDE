# ADR-0038: `guide` — рекомендатель аспекта по вопросу

- **Статус:** принято (R26, G3 п.35)
- **Дата:** 2026-12-27
- **Контекст.** У ArchIDE канонический набор из **10 аспектов** (structure, interface, data, behavior,
  process, access, deployment, quality, aggregation, crosscutting). Пользователю трудно выбрать,
  **какую диаграмму** смотреть под вопросом. Опыт **Archify** (`archify guide "<вопрос>"`) показывает:
  по формулировке стоит **предлагать** аспект и тип диаграммы. LLM здесь не обязателен и мешает
  детерминизму тестов.
- **Решение.**
  1. **`backend/guide.py`**: `suggest(text) -> {aspect, diagram, reason, score, keywords, candidates}` —
     детерминированный подсчёт по ключевым словам/синонимам 10 аспектов (имя аспекта в тексте — самый
     сильный сигнал). Аспект → тип диаграммы (`interface→sequence`, `data→erd`, `behavior→state`,
     `process→bpmn`, `deployment→deployment`, `quality/access→table`, `structure→c4`, …).
  2. **Эндпоинт** `POST /api/guide {q}` → рекомендация.
  3. **UI**: поле `guide: ask…` + кнопка `◎ guide` в тулбаре и команда в палитре (Ctrl+K) «Guide…»;
     `runGuide` открывает рекомендованный **аспектный вид** (существующий `setView`), статус — с причиной.
     `window.__archideGuide`/`__archideAspectView` — для тестов/внешних.
- **Последствия.** (+) Вопрос превращается в вид в один клик; ответ детерминирован и тестируем;
  ядро остаётся без внешних зависимостей. (−) Эвристика по ключевым словам приблизительна (не понимает
  контекст); «ответ как страница» (explainer) — вне рамок.
- **Ссылки.** ADR-0002 (диаграмма — проекция графа), ADR-0010 (тесты до реализации), ADR-0034
  (deep links — общий механизм вида), ADR-0037 (story), `backend/guide.py`, `backend/metamodel.py`,
  `frontend/app.js`, `frontend/index.html`, `tests/api/test_api.py`, `tests/browser/test_ui.mjs`.
