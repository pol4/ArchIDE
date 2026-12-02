# R6 · Реализация (опыт, RAG, синтез, проекты, Ф6–Ф11)

> Связанные: [`ARCHITECTURE.md`](ARCHITECTURE.md), [`NOTES.md`](NOTES.md).

## 1. Модули

- `backend/dialogue.py`: запись/история реплик; `summary`.
- `backend/feedback.py`: явная/неявная обратная связь; `summary`.
- `backend/docs.py`: загрузка/нарезка документов на маркированные чанки.
- `backend/rag.py`: поиск по маркерам и **заземлённый** ответ; проверка.
- `backend/design.py`: синтез архитектуры по описанию (design-from-description).
- `backend/projects.py`: проект как рабочая область (модели/прогоны/док/репозиторий).

## 2. Эндпоинты

- `GET/POST /api/dialogue`, `GET /api/dialogue/summary`.
- `GET/POST /api/feedback`, `GET /api/feedback/summary`.
- `GET/POST /api/projects`, `POST /api/projects/<id>/open`, `POST /api/templates`.
- Синтез — через `POST /api/reconstruct` с режимом design / `POST /api/models/<name>/scaffold`.
- RAG — документы в чате (`/api/docs`), ответ по маркированным фрагментам.

## 3. UI

- **Agent** (низ): чат, режим RAG, «Answer to verify», история промптов, attach doc.
- **Projects** (низ): создание/открытие проекта, реконструкция, загрузка/экспорт модели,
  документация, шаблоны.
- Синтез из чата → граф; подзакладки аспектов/дерево/ресайзы/перетаскивание.

## 4. Тесты (примеры)

- API: `Ф6.1` диалоги, `Ф6.2` обратная связь, `Ф7` RAG-верификация, `Ф10` проекты,
  `Ф11` синтез.
- Браузер: `runRagAnswer`, `runDialogueStore`, подзакладки/раскладка/синтез.

## 5. Артефакты

Коммиты 28.10: `feat(Ф6–Ф11)` синтез/документация/RAG/диалоги/обратная связь;
`feat(UI)` подзакладки/дерево/перетаскивание/ресайзы; `test` сквозные проверки Ф6–Ф11.
