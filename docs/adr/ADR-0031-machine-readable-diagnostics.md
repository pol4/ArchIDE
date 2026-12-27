# ADR-0031: Машинночитаемые диагностики со стабильными кодами

- **Статус:** принято (R21, G2)
- **Дата:** 2026-12-24
- **Контекст.** Замечания приходят из **трёх** независимых мест и в **разных формах**:
  ревьюер/реконсилер (`review`/`reconcile`) — список `{kind, node, message, severity?}`;
  формальный валидатор (`validate_graph`) — свободный текст `errors`/`warnings`;
  сравнение графов (`graphdiff`) — `{missing, extra, requirements}`. Потребителю (UI, CI,
  агенту) нужен **единый** машинночитаемый вид с **стабильными кодами правил** — как «repair
  receipt» у **Archify** (`--json` со стабильными rule-кодами).
- **Решение.**
  1. **Единый конверт** `backend/diagnostics.py`: `diagnostic(code, severity, subject, message,
     evidence, supported_fixes)` → `{code, severity, subject, message, evidence, supported_fixes}`.
     `code` берётся из **фиксированного набора** `RULE_CODES` (стабильные id правил).
  2. **Нормализаторы** по каждому источнику: `from_review` (kind → code+severity; `supported_fixes`
     из `proposals`), `from_validation` (`errors`→`validation_error`, `warnings`→`validation_warning`),
     `from_diff` (`missing`→`diff_missing_node`, `extra`→`diff_extra_node`,
     `uncovered`→`diff_requirement_uncovered`); `federate(...)` объединяет все три.
  3. **Аддитивная интеграция** (существующие поля сохраняются): `review()` получает `diagnostics`,
     `reconcile()` прокидывает его, `acceptance.accept()` — `diagnostics` из diff. Эндпоинт
     `/validate` не меняется: его свободный текст оборачивается `from_validation`.
- **Последствия.** (+) Один формат и стабильные коды для UI/CI/агента; можно ветвиться по `code`;
  интеграция аддитивна (старые поля не удалены). (−) Валидатор по-прежнему отдаёт свободный текст —
  коды для него обобщённые (`validation_error`/`validation_warning`); их уточнение — отдельная задача.
- **Ссылки.** ADR-0002 (граф — источник истины), ADR-0010 (тесты до реализации), `backend/diagnostics.py`,
  `backend/review.py`, `backend/acceptance.py`, `docs/ROADMAP.md` (раздел G2, п. 29).
