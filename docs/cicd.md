# CI/CD — Concert Microservices

## 1. Обзор

Для автоматизации сборки, тестирования и публикации Docker-образов используется GitHub Actions.

Workflow расположен в файле:

`.github/workflows/ci-cd.yml`

Для хранения Docker-образов используется GitHub Container Registry (GHCR).

## 2. Условия запуска

Workflow запускается автоматически:

- при push в ветку `feature/lab-5`;
- при push в ветку `main`;
- при создании или обновлении Pull Request в `main`.

## 3. Continuous Integration (CI)

Этап CI выполняется на GitHub-hosted runner с Ubuntu.

Последовательность:

1. Checkout — получение исходного кода репозитория.
2. Set up Python — установка Python 3.13.
3. Install dependencies — установка зависимостей из `requirements.txt`.
4. Run tests — запуск автоматических тестов:

```bash
python -m pytest tests/ -v
```

Если тесты завершаются с ошибкой, следующий этап не запускается.

## 4. Сборка Docker-образов

После успешного выполнения тестов запускается сборка Docker-образов.

Используется общий Dockerfile в корне проекта. Для выбора приложения применяется аргумент `SERVICE_PATH`.

Собираются три образа:

| Сервис | Docker image |
|---|---|
| Artist Service | concert-artist |
| Resource Service | concert-resource |
| Schedule Service | concert-schedule |

Локальная сборка выполняется командами:

```powershell
docker build --build-arg SERVICE_PATH=services/artist-service -t concert-artist:lab5 .
docker build --build-arg SERVICE_PATH=services/resource-service -t concert-resource:lab5 .
docker build --build-arg SERVICE_PATH=services/schedule-service -t concert-schedule:lab5 .
```

## 5. Continuous Delivery (CD)

Для публикации Docker-образов используется GitHub Container Registry (GHCR).

Публикация выполняется автоматически только после push в `main` и успешного прохождения тестов.

Публикуются три образа:

- `ghcr.io/<owner>/concert-artist:latest`
- `ghcr.io/<owner>/concert-resource:latest`
- `ghcr.io/<owner>/concert-schedule:latest`

Также для каждого образа создаётся тег с Git commit SHA.

## 6. Управление секретами

Для авторизации в GitHub Container Registry используется встроенный секрет GitHub Actions:

`secrets.GITHUB_TOKEN`

В workflow заданы разрешения:

- `contents: read` — чтение исходного кода;
- `packages: write` — публикация Docker-образов.

Отдельный Personal Access Token не требуется.

Файлы `.env` исключены из Docker build context через `.dockerignore`.

Реальные пароли и другие секретные данные не должны добавляться в Git или Docker-образы.

## 7. Проверка результата

Для проверки CI/CD необходимо:

1. Отправить изменения в `feature/lab-5`.
2. Открыть вкладку Actions в GitHub.
3. Проверить выполнение тестов и сборку трёх Docker-образов.
4. Создать Pull Request в `main` и проверить запуск workflow.
5. После слияния изменений в `main` проверить публикацию образов в GitHub Packages.

При успешной публикации образы доступны в разделе Packages репозитория GitHub.

## 8. Обработка ошибок

Если тесты завершаются с ошибкой, job сборки Docker-образов не выполняется благодаря зависимости `needs: tests`.

Если сборка одного из образов завершается с ошибкой, соответствующая job получает статус failure.

Подробный журнал выполнения можно посмотреть во вкладке Actions на GitHub.

## 9. Проверка неуспешного pipeline

Для демонстрации обработки ошибок можно создать отдельный тест с намеренно неверным утверждением, отправить его в отдельную тестовую ветку и проверить, что:

1. Job тестирования завершается со статусом failure.
2. Job сборки Docker-образов не запускается.
3. В GitHub Actions отображается журнал ошибки.

После демонстрации тест необходимо удалить или исправить.

Для отчёта сохраняются скриншоты успешного pipeline и примера неуспешного выполнения.

## 10. Результат

Реализован автоматизированный CI/CD pipeline для трёх микросервисов Concert Microservices.

GitHub Actions выполняет автоматические тесты, собирает Docker-образы и публикует их в GitHub Container Registry после успешного push в `main`.

Таким образом, реализованы основные этапы Continuous Integration и Continuous Delivery.
