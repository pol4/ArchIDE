# R2 · Реализация (модель и аспекты, Ф2)

> Связанные: [`ARCHITECTURE.md`](ARCHITECTURE.md), [`NOTES.md`](NOTES.md).

## 1. Модули

- `backend/model_store.py`: канонизация, `save_model/load_model`, `canonical_hash`.
- `backend/metamodel.py`: `NODE_TYPES`, `EDGE_TYPES`, `ASPECT_TYPES`, `ASPECT_SCHEMAS`,
  `aspectOf(node)`.
- `backend/graph_schema.py`: `validate_graph(graph)` (+ `validate_aspect_graph`).
- `backend/slice.py`: ядро срезов (scope/direction/depth).
- `backend/layouts.py`: автораскладки и группировки.
- `backend/analysis.py`: агрегаты/сводки уровня.
- `backend/archdoc.py`: текстовая документация модели (Markdown).

## 2. Канонизация и хэш

```
save_model(name, graph):  graph -> canonical json (sorted) -> sha256 -> data/models/<name>.json
```
Хэш возвращается клиенту; используется как версия и (в R4) как `expected_hash`.

## 3. Аспектные нотации (фронтенд)

`frontend/app.js`: рендереры `rApi` (операции `ƒ`), `rEr` (сущности/атрибуты/цилиндр,
связи-ромбы), `rState` (состояния/переходы/маркер входа), `rBpmn` (задачи/шлюзы/`flows_to`),
`rTree` (слои развёртывания), `rTable`, `rGraph`, `rSequence` (лифлайны/сообщения/фильтр
from-to из рёбер `calls/flows_to/publishes/subscribes`).

## 4. Мультиаспект и просмотр

- Подзакладки `#canvas-tabs` (`c4|process|data|…`) + `mode-tabs` (выбор вида).
- Срезы (панель View): `scope/direction/depth` → `/slice`.
- Раскладка/группы, перетаскивание с сохранением позиций (per-model layout).

## 5. Тесты (примеры)

- API: канонический хэш стабилен; `validate_graph` отклоняет невалидное; идентичность
  аспекта по типу.
- Браузер: подзакладки аспектов, нотации (ER/state/BPMN/tree/table), срезы, мультиаспект.

## 6. Артефакты

Коммиты 24.10: `feat(Ф2.5/Ф2.6)` aspect chips + overlay; `feat(Ф2.6b)` split;
`feat(Ф2.7)` slice engine + View panel.
