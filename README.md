# NIDS MLOps — обнаружение сетевых вторжений с полным циклом MLOps

Итоговый проект: система машинного обучения, которая классифицирует сетевые соединения
(норма / атака) и охватывает весь жизненный цикл модели — от данных до работающего сервиса
с мониторингом дрейфа.

**Выполнили:** Егорова П.Д., Миронова А.О., Цагараев С.А. (группа КТСО-01-23)<br>
**Проверил:** Чесалин А.Н.

## Материалы для защиты

| Материал | Файл |
|---|---|
| Пояснительная записка | [docs/Пояснительная_записка_NIDS_MLOps.docx](docs/Пояснительная_записка_NIDS_MLOps.docx) |
| Презентация | [docs/Презентация_NIDS_MLOps.pptx](docs/Презентация_NIDS_MLOps.pptx) |
| Видео демонстрации (запись экрана, 4,5 мин) | [docs/Демонстрация_NIDS_MLOps.mp4](docs/Демонстрация_NIDS_MLOps.mp4) |

Файлы открываются кнопкой «Download raw file» на странице файла.

| Этап | Инструмент |
|---|---|
| Код и конфигурация | Git |
| Данные и модель, воспроизводимый пайплайн | DVC (`dvc repro`) |
| Эксперименты, реестр моделей | MLflow (запуски, Model Registry, псевдоним `champion`) |
| Сервис модели | FastAPI в Docker |
| Поток входных данных | Apache Kafka (топик `network.traffic`) |
| Обработка потока | n8n: Kafka Trigger → HTTP-запрос к модели → запись в журнал |
| Журнал | PostgreSQL (таблица `predictions`) |
| Мониторинг | Grafana (дашборд «NIDS — мониторинг модели и дрейфа данных») |
| Дрейф данных | Evidently AI (DataDriftPreset, окно 500 последних событий) |

## Данные

KDD Cup 99 (10 %, 494 021 запись, 41 признак; после удаления дубликатов — 145 586).
Модель обучается на нормальном трафике и DoS-атаках. Атаки типов probe, R2L и U2R в обучение
не входят и подаются только в сценарии дрейфа — так моделируется появление новых атак.

## Структура

```
data/raw/            исходный CSV (под DVC)
data/processed/      train / test / reference (выход этапа prepare)
data/stream/         normal.csv и drift.csv — сценарии потока
src/                 prepare.py, train.py, evaluate.py, register.py
services/            model_service, producer, drift_monitor, n8n, grafana, postgres
tools/               make_dashboard.py, n8n_bootstrap.py
dvc.yaml, params.yaml, docker-compose.yml
```

## Запуск

```bash
cp .env.example .env            # задать пароли
python -m venv .venv && .venv/Scripts/pip install -r requirements.txt
docker compose up -d mlflow     # сервер экспериментов http://localhost:5000
python src/get_data.py          # данные KDD Cup 99 (удалённое хранилище DVC - локальная папка авторов,
                                # поэтому вне их компьютера данные загружаются заново; dvc repro
                                # затем воспроизводит выборки и модель по dvc.lock)
dvc repro                       # prepare -> train -> evaluate -> register
docker compose up -d --build    # Kafka, Postgres, сервис модели, n8n, мониторинг, Grafana
python tools/n8n_bootstrap.py   # учётная запись n8n и активация рабочего процесса
```

Демонстрация:

```bash
docker compose run --rm producer --scenario normal --rate 10 --limit 900
docker compose run --rm producer --scenario drift  --rate 10 --limit 1500
```

| Сервис | Адрес |
|---|---|
| Grafana | http://localhost:3000 (admin / GRAFANA_PASSWORD) |
| n8n | http://localhost:5678 |
| MLflow | http://localhost:5000 |
| Сервис модели (Swagger) | http://localhost:8000/docs |
| Отчёт Evidently | http://localhost:8085 |
