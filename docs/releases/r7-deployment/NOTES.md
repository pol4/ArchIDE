# R7 · Заметки и решения (развёртывание)

- **Дата:** 2026-10-30 · **Статус:** ✅.

## Цель
Один исходник — два способа запуска (станция и кластер).

## Объём
- All-in-one образ; docker-compose для станции; Helm-чарт для кластера; состояние на томе.

## Свидетельства
- Коммит 30.10; `deploy/Dockerfile`, `deploy/helm/archide/`.
- ADR-0001 (stdlib-ядро) делает образ компактным.

## Связанные документы
- [`ARCHITECTURE.md`](ARCHITECTURE.md), [`IMPLEMENTATION.md`](IMPLEMENTATION.md).
