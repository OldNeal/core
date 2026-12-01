# Old Neal Core

Old Neal Core — серверная часть Telegram-бота `oldneal-tg`. API управляет профилями и настройками пользователей, баллами активности, предметами, промокодами, организациями, газетами и игровыми вопросами. Через него бот также получает данные вики и статистику.

Приложение использует FastAPI и Uvicorn, PostgreSQL через SQLAlchemy и asyncpg, а также Redis для кэша и обмена данными с ботом. Схема PostgreSQL обновляется миграциями Alembic.

## Локальный запуск

Понадобятся Python 3.13, запущенный Redis и доступная база PostgreSQL. Создайте базу и пользователя, которому разрешено создавать таблицы в этой базе. Выполняйте команды из корня репозитория.

Создайте виртуальное окружение и установите зависимости. Alembic устанавливается отдельно от `requirements.txt`.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt alembic
```

На Linux и macOS используйте `.venv/bin/python` вместо `.\.venv\Scripts\python.exe`.

Создайте файл `.env` в корне и подставьте свои параметры подключения.

```dotenv
DB_HOST=127.0.0.1
DB_PORT=5432
DB_NAME=oldneal
DB_USER=oldneal
DB_PASSWORD=local_password

REDIS_HOST=127.0.0.1
REDIS_PORT=6379

VERSION=0.12.0
HOST=127.0.0.1
PORT=8000
DOCS=t
```

Если Redis требует пароль, задайте `REDIS_PASSWORD`. Для функций с правами администратора укажите внутренние ID пользователей Core в `ADMIN_USER_IDS` через запятую. `RELOAD=t` включает перезагрузку при изменении файлов, а `UVICORN_ACCESS_LOG=t` — журнал HTTP-запросов. Полный список параметров находится в [config.py](config.py).

Примените миграции, затем запустите Core.

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe run.py
```

При запуске Core проверяет соединения с PostgreSQL и Redis и загружает в Redis соответствия внутренних и Telegram ID пользователей.

## Проверка API

```sh
curl http://127.0.0.1:8000/
```

`GET /` возвращает сообщение и версию из `VERSION`. При `DOCS=t` доступны [Swagger UI](http://127.0.0.1:8000/docs), [ReDoc](http://127.0.0.1:8000/redoc) и [схема OpenAPI](http://127.0.0.1:8000/openapi.json). После изменения API клиент бота можно обновить по инструкции в `oldneal-tg/app/core/MANIFEST.md`.

### Чаты

Заголовок `chat_id` принимает внутренний `ChatDB.id`. При первой синхронизации вызовите `PUT /chat/update` без заголовка и передайте данные Telegram в JSON.

```json
{"telegram": {"tg_id": -1001234567890, "type": "supergroup", "fullname": "Старый Нил", "username": null}}
```

Core найдёт или зарегистрирует чат и вернёт `chat_id`, `owner_id`, `is_ban`, `telegram` и `settings`. Для последующих обновлений передавайте полученный `chat_id` в заголовке. Если он связан с другим Telegram ID, Core вернёт `409`.

Чтобы назначить владельца, передайте `owner_id` с внутренним `UserDB.id` в `PUT /chat/update`. Если поля нет, текущий владелец сохраняется. Значение `null` снимает привязку. При удалении пользователя поле также сбрасывается в `null`.

`GET /chat` возвращает сохранённые данные по заголовку `chat_id` или query-параметру `tg_id`.

`DELETE /chat` принимает те же идентификаторы. Если указаны оба, они должны относиться к одному чату. Core удаляет запись чата вместе с настройками и данными Telegram, очищает привязки в Redis и возвращает удалённые данные в формате `GET /chat`. Без идентификатора Core возвращает `422`, для отсутствующего чата или несовпадающих идентификаторов — `404`.

Операции с настройками принимают внутренний ID чата в заголовке `chat_id`.

Любой запрос API может передать `chat_settings` в виде JSON, например `{"auto_delete_messages":true,"message_ttl_minutes":5}`. Core проверяет формат и сохраняет значения в `request.state.chat_settings` на время запроса. Для изменения сохранённых настроек используйте эндпоинты `/chat/settings`.

| Маршрут | Назначение |
| --- | --- |
| `POST /chat/settings` | Значения и метаданные настроек по группам |
| `POST /chat/settings/values` | Только значения настроек в поле `values` |
| `PATCH /chat/settings/redact` | Изменение значений, например `{"parametrs": {"message_ttl_minutes": 5}}` |
| `PATCH /chat/settings/default` | Сброс через `to_default` с одним из полей `parametr`, `group` или `is_all: true` |

- `redact_setting` задаёт минимальную роль для редактирования настроек. `owner` разрешает правки владельцу, `admin` — владельцу и администраторам, `member` — всем участникам. По умолчанию используется `admin`.
- `auto_delete_messages` включает автоудаление ответов бота при значении `true`. По умолчанию автоудаление выключено (`false`), выбранная задержка сохраняется.
- `message_ttl_minutes` хранит задержку от 1 до 1440 целых минут (1 день). Значение `0` означает «выключено», `null` — «использовать общий таймер бота». Ранее сохранённые секунды округляются вверх до целой минуты.

Core хранит и выдаёт эти настройки. Роль участника Telegram и удаление сообщений обрабатывает клиент. Метаданные доступны через `GET /settings/name?type=chat&tag=message_ttl_minutes`.

В ответах с полем `user` Core также возвращает поле `chat` с данными чата из заголовка `chat_id`. Если заголовок не передан или чат не найден, поле содержит `null`.

## Запуск в Docker

Сначала примените миграции к PostgreSQL командой из раздела локального запуска. Образ запускает `python run.py`, а миграции выполняются отдельно.

```sh
docker build -t oldneal-core .
docker run --rm --name oldneal-core --network oldneal -p 127.0.0.1:8000:8000 --env-file .env.docker oldneal-core
```

Пример предполагает, что PostgreSQL и Redis доступны в существующей сети `oldneal`. В `.env.docker` укажите доступные из контейнера имена хостов в `DB_HOST` и `REDIS_HOST` и задайте `HOST=0.0.0.0` и `PORT=8000`.

## Структура проекта

| Путь | Назначение |
| --- | --- |
| [`run.py`](run.py) | Приложение FastAPI и точка входа |
| [`app/api/`](app/api/) | Маршруты, зависимости и middleware |
| [`app/service/`](app/service/), [`app/logic/`](app/logic/) | Сервисы и бизнес-логика |
| [`app/validate/`](app/validate/) | Схемы Pydantic для API и логики |
| [`app/db/`](app/db/), [`alembic/`](alembic/) | Модели, DAO и миграции PostgreSQL |
| [`app/redis/`](app/redis/) | Хранилища Redis |
| [`templates/`](templates/README.md) | Заготовки модулей и компонентов |

## Лицензия

[MIT](LICENSE).
