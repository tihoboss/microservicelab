# Concert Microservices

Учебная микросервисная система для планирования концертов и назначения технических команд.

## Состав системы

| Компонент | Порт | Ответственность | База |
|---|---:|---|---|
| Artist Service | 8001 | Музыкальные группы и участники | artist_db |
| Resource Service | 8002 | Площадки и технические команды | resource_db |
| Schedule Service | 8003 | Концертные события и проверка конфликтов | schedule_db |
| Assignment Service | 8004 | Назначения технических команд | assignment_db |
| API Gateway | 8000 | Единая точка входа клиента | — |
| RabbitMQ | 5672 / UI 15672 | Асинхронные события | — |

В папке `api` три дополнительные YAML-схемы (approval, notification, reporting) сохранены как будущие проектные контракты, а не как запущенные сервисы.

Сервисы используют отдельные базы данных. Межсервисные связи по ID являются логическими: внешние ключи между разными базами не создаются.

## Используемые технологии

- Python и Flask — REST API.
- SQLAlchemy — работа с базами данных.
- PostgreSQL — хранение данных.
- RabbitMQ — асинхронный обмен сообщениями.
- API Gateway — маршрутизация запросов.
- pytest — автоматическое тестирование.
- Docker — контейнеризация сервисов.
- GitHub Actions — автоматизация CI/CD.
- GitHub Container Registry (GHCR) — хранение Docker-образов.

## Требования

- Python 3.11+
- PostgreSQL (в текущей конфигурации порт 3609)
- Docker Desktop и Docker Compose
- Git

## Установка

Из корня проекта в PowerShell:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Для каждого сервиса скопируйте `.env.example` в `.env` и замените `CHANGE_ME` на пароль PostgreSQL.

Создайте в PostgreSQL базы:

- artist_db
- resource_db
- schedule_db
- assignment_db

Не публикуйте `.env` и не отправляйте реальные пароли.

Запустите RabbitMQ:

```powershell
docker compose up -d rabbitmq
docker compose ps
```

## Запуск сервисов

Откройте пять отдельных PowerShell-терминалов в корне проекта.

В каждом активируйте виртуальное окружение:

```powershell
.\.venv\Scripts\Activate.ps1
```

Затем запустите сервисы:

```powershell
.\run_service.ps1 artist
```

В остальных терминалах:

```powershell
.\run_service.ps1 resources
.\run_service.ps1 schedule
.\run_service.ps1 assignments
.\run_service.ps1 gateway
```

Gateway: http://127.0.0.1:8000/health

RabbitMQ UI: http://127.0.0.1:15672 (guest / guest; только локальная разработка).

Клиентские запросы выполняйте через Gateway, а не напрямую к портам сервисов.

## REST API через Gateway

- `POST /artist/api/v1/groups`
- `GET /artist/api/v1/groups`
- `POST /resources/api/v1/venues`
- `POST /resources/api/v1/teams`
- `POST /schedule/api/v1/events`
- `GET /schedule/api/v1/events`
- `POST /assignments/api/v1/assignments`
- `GET /assignments/api/v1/assignments`

Создание события и назначения одной командой (Saga):

`POST /workflow/concerts`

Пример тела запроса:

```json
{
  "title": "Summer Concert",
  "artist_group_id": 1,
  "venue_id": 1,
  "start_time": "2027-04-15T18:00:00+09:00",
  "end_time": "2027-04-15T21:00:00+09:00",
  "team_id": 1
}
```

Передайте уникальный заголовок `Idempotency-Key`.

Gateway сначала создаёт событие, затем назначение. Если назначение не удаётся, Saga пытается отменить событие (компенсация). В ответе возвращается статус компенсации.

## Синхронное и асинхронное взаимодействие

1. Schedule Service синхронно проверяет группу в Artist Service и площадку в Resource Service.
2. Assignment Service синхронно проверяет событие в Schedule Service и команду в Resource Service.
3. После создания события Schedule Service записывает `event.created` в transactional outbox. Фоновый publisher отправляет событие в RabbitMQ и помечает запись опубликованной.
4. Assignment Service получает `event.created` и сохраняет его в inbox с дедупликацией.
5. После создания назначения Assignment Service публикует `assignment.created`; Schedule Service получает его и обновляет статус события на `ASSIGNED`.

## Надёжность и обработка ошибок

- `Idempotency-Key` обязателен для создания событий и назначений.
- Повтор с тем же ключом и тем же телом возвращает сохранённый ответ.
- Тот же ключ с другим телом возвращает `409 Conflict`.
- Ошибки API нормализуются в формате `application/problem+json`.
- Transactional outbox используется для публикации `event.created`.
- Assignment Service сохраняет входящие события в inbox и дедуплицирует их по ID события.
- Saga выполняет компенсационную отмену события, если назначение не удалось.

## Docker

В проекте используется общий Dockerfile для сборки трёх микросервисов.

Сборка Artist Service:

```powershell
docker build --build-arg SERVICE_PATH=services/artist-service -t concert-artist:lab5 .
```

Сборка Resource Service:

```powershell
docker build --build-arg SERVICE_PATH=services/resource-service -t concert-resource:lab5 .
```

Сборка Schedule Service:

```powershell
docker build --build-arg SERVICE_PATH=services/schedule-service -t concert-schedule:lab5 .
```

Проверка созданных образов:

```powershell
docker images
```

Для контейнерного запуска Artist, Resource и Schedule Services используют `0.0.0.0`. Переменная `DATABASE_URL` должна передаваться контейнеру через окружение. Файлы `.env` исключены из Docker build context.

## CI/CD

Для автоматизации тестирования и сборки используется GitHub Actions.

Workflow находится в файле:

`.github/workflows/ci-cd.yml`

Pipeline автоматически выполняет:

1. Получение исходного кода репозитория.
2. Установку Python 3.13.
3. Установку зависимостей из `requirements.txt`.
4. Запуск автоматических тестов через pytest.
5. Сборку Docker-образов Artist, Resource и Schedule.
6. Публикацию образов в GitHub Container Registry после push в `main`.

Для публикации используется встроенный GitHub Actions Token (`GITHUB_TOKEN`).

Подробное описание CI/CD находится в файле [docs/cicd.md](docs/cicd.md).

## Тесты

Запуск всех автоматических тестов:

```powershell
python -m pytest tests/ -v
```

Краткий вариант:

```powershell
python -m pytest -q
```

Юнит-тесты не требуют запуска PostgreSQL. Интеграционные проверки реального межсервисного взаимодействия выполняются после запуска необходимых сервисов и RabbitMQ.

## Ограничения учебной реализации

- Для контейнерного запуска требуется настроить сетевое взаимодействие с PostgreSQL и RabbitMQ.
- RabbitMQ использует локальные учётные данные guest/guest; это не production-конфигурация.
- Компенсация Saga — best effort: если Schedule Service недоступен во время компенсации, Gateway сообщает `COMPENSATION_FAILED`; автоматический повтор компенсации не реализован.
- Назначение команды не блокирует её календарь на уровне отдельного временного интервала.

## Проверенные сценарии демонстрации

### 1. Успешное создание концерта и назначение команды (Happy Path)

Цель — проверить сквозной бизнес-процесс, в котором участвуют несколько компонентов системы.

Последовательность:

1. Клиент отправляет запрос через API Gateway.
2. Gateway обращается к Schedule Service.
3. Schedule Service проверяет музыкальную группу через Artist Service.
4. Schedule Service проверяет площадку через Resource Service.
5. Событие сохраняется в базе Schedule Service.
6. Schedule Service публикует `event.created` через RabbitMQ.
7. Assignment Service получает событие и сохраняет его в EventInbox.
8. Gateway обращается к Assignment Service для назначения технической команды.
9. Assignment Service проверяет концерт и команду.
10. Назначение сохраняется в базе Assignment Service.
11. Assignment Service публикует `assignment.created`.
12. Schedule Service получает событие и меняет статус концерта на `ASSIGNED`.

Проверенный результат:

- ID события: 4
- Название: ATEEZ Saga Test - Success
- ID назначения: 3
- Статус: ASSIGNED

### 2. Ошибка назначения и компенсация Saga (Failure Path)

Цель — проверить обработку сбоя и выполнение компенсирующего действия.

Условия: при создании концерта указывается несуществующая техническая команда с ID `99999`.

Последовательность:

1. Клиент отправляет запрос через API Gateway.
2. Gateway создаёт концерт через Schedule Service.
3. Schedule Service сохраняет новое событие.
4. Gateway обращается к Assignment Service.
5. Assignment Service проверяет наличие команды.
6. Resource Service сообщает, что команда не существует.
7. Назначение не создаётся.
8. Gateway запускает компенсирующее действие Saga.
9. Schedule Service получает запрос на отмену концерта.
10. Статус концерта меняется на `CANCELLED`.

Проверенный результат:

- ID события: 5
- Название: ATEEZ Saga Test - Compensation
- Статус: CANCELLED

### 3. Асинхронное взаимодействие

В системе реализованы два направления обмена сообщениями.

`event.created`:

- Источник: Schedule Service.
- Получатель: Assignment Service.
- Брокер: RabbitMQ.
- Механизм: EventInbox.

`assignment.created`:

- Источник: Assignment Service.
- Получатель: Schedule Service.
- Брокер: RabbitMQ.
- Действие: обновление статуса концерта на `ASSIGNED`.

### 4. Идемпотентность

Для операций создания музыкальных групп, событий и назначений используется заголовок `Idempotency-Key`.

При повторном запросе с тем же ключом и телом возвращается сохранённый результат. При использовании одного ключа с другим содержимым предусмотрен ответ `409 Conflict`.

## Вывод

Реализована микросервисная система планирования концертов, состоящая из четырёх бизнес-сервисов и API Gateway.

Реализованы синхронные REST-вызовы, асинхронный обмен через RabbitMQ, отдельные базы данных сервисов, обработка ошибок, идемпотентность и компенсационный механизм Saga.

В рамках Lab 5 добавлены Dockerfile для сборки трёх сервисов, GitHub Actions workflow для автоматического тестирования и сборки, а также публикация Docker-образов в GitHub Container Registry.
