# Concert Microservices

Учебная микросервисная система для планирования концертов и назначения технических команд.

## Состав

| Компонент | Порт | Ответственность | База |
|---|---:|---|---|
| Artist Service | 8001 | Музыкальные группы и участники | artist_db |
| Resource Service | 8002 | Площадки и технические команды | resource_db |
| Schedule Service | 8003 | Концертные события и проверка конфликтов | schedule_db |
| Assignment Service | 8004 | Назначения технических команд | assignment_db |
| API Gateway | 8000 | Единая точка входа клиента | — |
| RabbitMQ | 5672 / UI 15672 | Асинхронные события | — |

В папке `api` три дополнительные YAML-схемы (approval, notification, reporting) сохранены как будущие проектные контракты, а не как запущенные сервисы.\n\nСервисы используют отдельные базы данных. Межсервисные связи по ID являются логическими: внешние ключи между разными базами не создаются.

## Требования

- Python 3.11+
- PostgreSQL (в текущей конфигурации порт 3609)
- Docker Desktop и Docker Compose для RabbitMQ

## Установка

Из корня проекта в PowerShell:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Для каждого сервиса скопируйте `.env.example` в `.env` и замените `CHANGE_ME` на пароль PostgreSQL. Создайте в PostgreSQL базы `artist_db`, `resource_db`, `schedule_db`, `assignment_db`. Не публикуйте `.env` и не отправляйте реальные пароли.

Запустите брокер:

```powershell
docker compose up -d rabbitmq
docker compose ps
```

## Запуск

Откройте пять отдельных PowerShell-терминалов в корне проекта и выполните по одной команде в каждом:

```powershell
.\.venv\Scripts\Activate.ps1
.\run_service.ps1 artist
```

В остальных терминалах замените `artist` на `resources`, `schedule`, `assignments` и `gateway`.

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

Тело запроса:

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

Передайте уникальный заголовок `Idempotency-Key`. Gateway сначала создаёт событие, затем назначение. Если назначение не удаётся, Saga пытается отменить событие (компенсация). В ответе возвращается статус компенсации.

## Синхронное и асинхронное взаимодействие

1. Schedule Service синхронно проверяет группу в Artist Service и площадку в Resource Service.
2. Assignment Service синхронно проверяет событие в Schedule Service и команду в Resource Service.
3. После создания события Schedule Service записывает `event.created` в transactional outbox. Фоновый publisher отправляет событие в RabbitMQ и помечает запись опубликованной. При ошибке публикации запись остаётся для повторной попытки.
4. Assignment Service получает `event.created` и сохраняет его в inbox с дедупликацией.
5. После создания назначения Assignment Service публикует `assignment.created`; Schedule Service получает его и обновляет статус события на `ASSIGNED`.

## Надёжность и ошибки

- `Idempotency-Key` обязателен для создания событий и назначений. Повтор с тем же ключом и тем же телом возвращает сохранённый ответ; тот же ключ с другим телом возвращает 409.
- Ошибки API нормализуются в формате `application/problem+json` с полями `type`, `title`, `status`, `detail`.
- Transactional outbox используется для публикации `event.created`.
- Assignment Service сохраняет входящие `event.created` в inbox и дедуплицирует их по ID события.
- Saga выполняет компенсационную отмену события, если назначение не удалось.

## Тесты

```powershell
python -m pytest -q
```

Юнит-тесты не требуют запуска PostgreSQL. Интеграционные проверки реального межсервисного взаимодействия выполняются после запуска всех сервисов и RabbitMQ.

## Ограничения учебной реализации

- Сервисы привязаны к `127.0.0.1` для локальной демонстрации; для развёртывания в контейнерах потребуется отдельная конфигурация сети и секретов.
- RabbitMQ использует локальные учётные данные guest/guest; это не production-конфигурация.
- Компенсация Saga — best effort: если Schedule Service недоступен во время компенсации, Gateway сообщает `COMPENSATION_FAILED`; автоматический повтор компенсации не реализован.
- Назначение команды не блокирует её календарь на уровне отдельного временного интервала, поскольку текущая модель назначения содержит только event_id и team_id.
