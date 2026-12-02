# R8 · Реализация (платформа `farm`, Ф12)

> Связанные: [`ARCHITECTURE.md`](ARCHITECTURE.md), [`NOTES.md`](NOTES.md).

## 1. Файлы платформенного репозитория

```
scripts/
  sync-upstream.sh   копирует archide-poc/ из upstream в vendor/archide-poc, пишет vendor/UPSTREAM
  build-image.sh     сборка образа; --in-cluster --commit (BuildKit Job + дигест в манифест)
  smoke.sh           read-only проверка тенанта (ns/ESO/deploy/service/ingress/health/metrics/Argo)
deploy/
  Dockerfile         образ для Harbor (из vendor/)
  build-job.yaml     Job archide-build (init: git clone main; buildctl push)
  tenant/            ns, quota, SA, SecretStore, ExternalSecret, NetworkPolicy, 60-app.yaml, …
```

## 2. `deploy/tenant/60-app.yaml`

Deployment `archide` (образ по дигесту из Harbor), init-контейнер `ca-bundle` (системные
корни + корень платформы), env (data/host/port/runner/llm/oidc/log), probes `/healthz`,
resources requests/limits, volumeMounts (`/data`, `/tmp`, `/ca`), volumes (PVC, emptyDir,
configMap platform-ca). Service/Ingress (TLS `platform-ca`)/PVC.

## 3. Аутентификация и наблюдаемость в `server.py`

- `/auth/login` (302 → Keycloak), `/auth/callback|/callback`, `/auth/logout`, `/auth/me`;
  `_guard(route)`: `/api/*` под сессией (иначе 401 с `login`), `/healthz|/readyz|/auth/*` — открыты.
- `/metrics` (Prometheus `archide_info` и пр.); структурные логи в stdout.

## 4. Процесс деплоя

1. Upstream: коммит продукта. 2. `sync-upstream.sh` (vendor). 3. commit+push vendor в
платформенный `main`. 4. `build-image.sh --in-cluster --commit` (Job собирает+пушит,
подставляет дигест). 5. push манифеста → ArgoCD синхронизирует `t-archide-app`.

## 5. Тесты / проверки

- `scripts/smoke.sh` (11/13 на момент R8; FAIL — Vault ExternalSecrets, не приложение).
- API/browser e2e — с включённым OIDC-входом (`runAuthGuard`).

## 6. Артефакты

Коммиты 05–06.11: план миграции, Ф12.1 OIDC, Ф12.2 метрики/логи, Ф12.4 BuildKit,
Ф12.7 OTLP. Решения — [ADR-0014](../../adr/ADR-0014-gitops-deploy-farm.md).
