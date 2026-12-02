# R7 · Реализация (развёртывание)

> Связанные: [`ARCHITECTURE.md`](ARCHITECTURE.md), [`NOTES.md`](NOTES.md).

## 1. Файлы

```
deploy/
  Dockerfile            all-in-one образ (server+UI+agent), non-root, /data
  entrypoint.sh         config.json из переменных окружения
  build.sh              сборка (+ опционально push)
  docker-compose.yml    запуск на станции (том archide-data)
  helm/archide/
    Chart.yaml
    values.yaml         значения по умолчанию (локальный/любой кластер)
    values-farm.yaml    значения для кластера farm (образ по дигесту, OIDC настройки)
```

## 2. `Dockerfile`

- База: `python:3.11-slim` (на платформе — через pull-through кэш).
- Ставится только `git`, `ca-certificates` (без `pip install`).
- Копируется `server.py`, `backend/`, `agent/`, `frontend/`, `agents/`, `data/`.
- `USER 1000:1000`, `VOLUME /data`, `EXPOSE 8000`, `HEALTHCHECK` на `/api/agents`.

## 3. `entrypoint.sh`

Формирует `config.json` из env (data/host/port/runner/llm/max_repairs), затем запускает
`server.py`. Идемпотентно (не перезаписывает существующий конфиг без нужды).

## 4. Helm

- `values.yaml`: `image.{repository,tag,digest,pullPolicy,pullSecrets}`, `config.*`,
  `persistence.*`, `service.*`, `ingress.*`, `resources.*`.
- `values-farm.yaml`: `harbor.platform.local/archide/archide@<digest>`, ingress
  `archide.platform.local`, PVC `ceph-rwo`.
- Шаблоны кладут Deployment/Service/PVC/Ingress/Secret.

## 5. Проверки

- Локально: `./deploy/build.sh && docker compose -f deploy/docker-compose.yml up --build` → `:8000`.
- Кластер (сухой прогон): `helm template … | kubectl apply --dry-run=server -f -`.

## 6. Артефакты

Коммит 30.10: `deploy: два варианта развёртывания из общего дерева — контейнер для
станции и Helm-чарт для кластера`.
