# Загрузка модели (сценарий)

Как открыть уже сохранённую модель в ArchIDE. Один и тот же процесс в локальной
и в серверной (платформенной) версии — отличается только способ входа.

Сводный лист по шагам: ![Загрузка модели](screens/load-process-sheet.png)

## Предусловия
- Модель уже сохранена на сервере в каталоге данных: `data/models/<имя>.json`
  (в платформенной версии — `/data/models/<имя>.json` на PVC).
- Открыт UI: локально `http://127.0.0.1:8000`, на платформе
  `https://archide.platform.local` (нужен вход в Keycloak).

## Шаги

### 1. Открыть панель Projects
В **нижней панели** выбрать вкладку **Projects**.

![Открыть вкладку Projects](screens/51-load-2-open-projects.png)

Панель раскрывается; видна строка загрузки: поле **`model name`**, кнопки
**Load**, **Export**, **Documentation**, **Import**.

![Панель Projects](screens/52-load-3-projects-pane.png)

> Верхний селектор слева от кнопки **＋ Project** — это **активный проект**; он не
> означает, что граф уже загружен.

### 2. Ввести имя модели
В поле **`model name`** набрать имя модели (например, `MLScan`) — без `.json`.

![Поле имени модели](screens/53-load-4-name-field.png)
![Имя введено](screens/54-load-5-typed.png)

### 3. Нажать Load
Нажать **Load**.

![Кнопка Load](screens/55-load-6-load-button.png)

### 4. Результат
Справа рисуется граф (C4-вид), слева заполняется **дерево сущностей C4**, в
статус-строке — `model loaded: <имя>`. Дальше работают подзакладки
`C4 | Processes | Data | States | Interfaces | …` и переключатель вида
`Graph | BPMN | Sequence | …` под строкой подзакладок.

![Модель загружена](screens/56-load-7-loaded-c4.png)
![Аспект Processes](screens/57-load-8-processes.png)

## Проверка
- В статусе появилось `model loaded: <имя>`.
- На канвасе есть элементы, слева — дерево.
- `GET /api/models` (под сессией) содержит это имя в списке.

## Варианты
- **Загрузка файла с диска.** Кнопка **Import** в той же строке принимает `.json`
  модели и сохраняет её на сервере как новую модель (спросит подтверждение, если
  имя занято).
- **Серверная (платформенная) версия.** Вход через Keycloak, затем шаги те же.
  Если файла модели на PVC нет, его можно положить без входа:
  ```bash
  POD=$(kubectl --context farm -n t-archide-app get pod -l app=archide -o jsonpath='{.items[0].metadata.name}')
  kubectl --context farm -n t-archide-app cp archide-poc/data/models/MLScan.json "$POD":/data/models/MLScan.json
  ```

## Как переснять кадры
```bash
# локальный сервер с моделью в data/models
python3 archide-poc/server.py            # порт 8000
cd tests/browser
ARCHIDE_URL=http://127.0.0.1:8000 MODEL=MLScan node capture_load.mjs
```
Скрипт пишет кадры `50…57` и не требует реального LLM.

## Связанные документы
- `docs/ARCHITECT_GUIDE_UI.md` — устройство интерфейса (подзакладки, дерево, панели).
- `docs/RECONSTRUCTION_GUIDE.md` — как получить модель из репозитория/документации.
- `docs/EXAMPLE_GUIDE.md` — разбор примеров и типовых проблем.
