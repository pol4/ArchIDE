# ADR-0042: GitHub Action — drift guard в CI

- **Статус:** принято (R30, G4 п.39)
- **Дата:** 2026-12-27
- **Контекст.** Расхождение между **целевой** архитектурой (модель архитектора) и **доставленной**
  (результат кодогенерации/рендера) важно ловить в **CI** на PR. Опыт **Archify** (`archify-action`,
  `fail-on-drift`) и **Repomix** (composite-action) показывает: нужен лёгкий гейт без LLM.
  У ArchIDE уже есть приёмочный `graphdiff.diff` (цель ↔ результат) — его и надо обернуть.
- **Решение.**
  1. **`archide-poc/ci_drift.py`** — stdlib-CLI: `--target <json> --result <json> [--scope <id>]
     [--fail-on-drift] [--json <out>]`. Грузит две модели, гоняет `graphdiff.diff`, печатает сводку,
     пишет **delta-JSON** (verdict/drift/summary/requirements/changed/missing_in_scope) и выходит с
     кодом **1** при дрейфе (missing in-scope / changed / uncovered requirements) — только с `--fail-on-drift`.
  2. **`.github/actions/archide-drift/action.yml`** — **composite** action: входы `target`, `result`,
     `fail-on-drift`, `output`; запускает CLI на файлах моделей из репозитория PR.
  3. **Без LLM/сети**: гейт работает на закоммиченных моделях; «диаграмма изменений» — это delta-JSON
     (рендер PNG/комментариев — в приложении).
- **Последствия.** (+) PR можно блокировать при расхождении цели и результата; артефакт отчёта
  прикладывается к job; ядро переиспользуется, поведение детерминировано. (−) Требует, чтобы в PR были
  две модели (цель и результат); авто-рендер диаграммы/комментария в PR — за рамками пункта (нужен браузер в CI).
- **Ссылки.** ADR-0002 (граф — источник истины), ADR-0010 (тесты до реализации),
  ADR-0039 (delta), `archide-poc/ci_drift.py`, `.github/actions/archide-drift/action.yml`,
  `tests/api/test_api.py` (`G4 ci …`).
