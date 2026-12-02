# R8 · Заметки и решения (платформа `farm`, Ф12)

- **Дата:** 2026-11-05/06 · **Фаза:** Ф12 · **Статус:** ✅ (развёрнуто на `farm`).

## Цель
Соответствие политикам платформы и онбординг тенанта `t-archide-app`.

## Объём
- OIDC-вход, метрики/логи/трейсы, секреты из Vault (ESO), netpol/PSS, GitOps (ArgoCD),
  BuildKit-сборка, план миграции.

## Принятые решения (ADR)
- [ADR-0014](../../adr/ADR-0014-gitops-deploy-farm.md) — GitOps/ArgoCD, дигест-образы, тенант.

## Свидетельства
- Коммиты 05–06.11; `deploy/tenant/`, `deploy/build-job.yaml`, `scripts/*`.
- Первый деплой тенанта (образ, rev ArgoCD в истории платформенного репо).

## Связанные документы
- [`ARCHITECTURE.md`](ARCHITECTURE.md), [`IMPLEMENTATION.md`](IMPLEMENTATION.md).
