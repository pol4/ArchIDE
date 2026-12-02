# R8 · Архитектура (платформа `farm`, Ф12)

> Версия: R8 (2026-11-05/06). Связанные: [`IMPLEMENTATION.md`](IMPLEMENTATION.md), [`NOTES.md`](NOTES.md).

## 1. Назначение

Развернуть ArchIDE как **тенант платформы** `farm` с соблюдением её политик: тенант
`t-<project>-*`, образы по дигесту (не `latest`), PSS/NetworkPolicy, секреты из Vault,
GitOps через ArgoCD, сборка образов штатным механизмом.

## 2. Разделение репозиториев

```mermaid
graph LR
  GH["GitHub pol4/ArchIDE (локальная версия)"] -->|sync-upstream| Vend["vendor/archide-poc (снимок)"]
  Vend --> Plat["git.platform.local/archide/archide.git"]
  Plat --> Argo["ArgoCD: tenant-archide"]
  Argo --> NS["ns t-archide-app"]
  Build["BuildKit Job (archide-build)"] --> Harbor["harbor.platform.local/archide/archide"]
  Harbor --> NS
```

## 3. Рантайм тенанта

- **Deployment** `archide` (Recreate, RWO-PVC), Service, Ingress `archide.platform.local`, PVC `archide-data`.
- **Auth:** `ARCHIDE_AUTH=oidc` (Keycloak платформы, realm `tenants`), redirect `/callback`.
- **Наблюдаемость:** `ARCHIDE_LOG_FORMAT=json` (Loki), `/metrics` (Prometheus), OTLP-трейсы.
- **Секреты:** `archide-secrets` (OIDC/LLM/session, git-token) и `harbor-pull` — из Vault через ESO.
- **Сеть:** default-deny + DNS/DaaS + ingress; egress к LLM (`allow-llm-egress`).
- **Политики:** `runAsNonRoot`, read-only rootfs, drop caps, seccomp RuntimeDefault.

## 4. Сборка образа (штатный механизм)

BuildKit-демон `buildkitd.pf-ci.svc:1234`; Job `archide-build` клонирует `main` (токен из
`archide-secrets`), собирает `deploy/Dockerfile` из `vendor/archide-poc/` и пушит в Harbor
кредом проекта. Дигест подставляется в `deploy/tenant/60-app.yaml`.

## 5. Границы R8

Без подписи образов (Kyverno ImageValidatingPolicy на момент релиза не enforced);
UI-организация переработана в R10.
