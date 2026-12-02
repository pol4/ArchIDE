# R7 · Архитектура (развёртывание: станция и кластер)

> Версия: R7 (2026-10-30). Связанные: [`IMPLEMENTATION.md`](IMPLEMENTATION.md), [`NOTES.md`](NOTES.md).

## 1. Назначение

Один и тот же исходник `archide-poc/` даёт **два способа запуска**: локальную «станцию»
(один контейнер со всем внутри) и **Kubernetes** (тот же образ + Deployment/Service/
Ingress/PVC/Secret через Helm).

## 2. Образ

All-in-one: HTTP-сервер + UI + встроенный агент в процессе (`ARCHIDE_RUNNER=local`) —
контейнеру **не нужен Docker-сокет**. Non-root (uid 1000), состояние на `/data`.

## 3. Два профиля запуска

```mermaid
graph LR
  Src["archide-poc/ (общий код)"] --> Img["образ archide (Dockerfile)"]
  Img --> Compose["docker compose (станция)"]
  Img --> Helm["helm upgrade --install (кластер)"]
```

## 4. Конфигурация

Первичная настройка `config.json` из переменных окружения (`entrypoint.sh`):
`ARCHIDE_DATA`, `ARCHIDE_HOST/PORT`, `ARCHIDE_RUNNER`, `ARCHIDE_LLM_BASE_URL/MODEL/API_KEY/MODE`,
`ARCHIDE_MAX_REPAIRS`. Быстрый старт без модели: `ARCHIDE_LLM_MODE=mock`.

## 5. Состояние и обновление

- Том `archide-data` → `/data` (модели/прогоны/проекты/раскладки/доки); контейнер можно
  удалять/пересобирать без потери результатов.
- Обновление: `deploy/build.sh && docker compose ... up -d --build` (станция).

## 6. Границы R7

Требования платформы `farm` (OIDC/PSS/ESO/GitOps) — R8.
