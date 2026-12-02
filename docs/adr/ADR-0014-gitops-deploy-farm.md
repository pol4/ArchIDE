# ADR-0014: Деплой на `farm` — GitOps, дигест-образы, тенант

- **Статус:** принято
- **Дата:** 2026-11-06
- **Контекст.** Платформа `farm` требует: тенант `t-<project>-*`, образы без `latest`
  (по дигесту), подпись/проверка образов, PSS/NetworkPolicy, секреты из Vault (ESO),
  GitOps через PR; прямой `kubectl apply` в кластер запрещён.
- **Решение.** Деплой — **GitOps**: ArgoCD-приложение `tenant-archide` читает
  `deploy/tenant/` из репозитория платформы (`git.platform.local/archide/archide.git`,
  `main`). Образ собирается **BuildKit-Job’ом в кластере** (`deploy/build-job.yaml`) из
  `vendor/archide-poc/` (снимок продукта, `scripts/sync-upstream.sh`) и пушится в Harbor
  кредом проекта (`harbor-pull`). Дигест подставляется в `60-app.yaml` скриптом
  `scripts/build-image.sh --in-cluster --commit`. Состояние — на PVC `archide-data`.
- **Последствия.** (+) Соответствие политикам; воспроизводимый деплой; состояние вне пода.
  (−) Правки только через репозиторий/PR; сборка асинхронна; нужен доступ к Harbor/подписи.
- **Ссылки.** [`docs/RELEASES.md`](../RELEASES.md) (R8), `deploy/`, ADR-0005.
