# Шаблоны Old Neal

Здесь собраны заготовки для `oldneal-core` и `oldneal-tg`. Сквозной пример `Sample` читает записи из PostgreSQL через Core API и показывает первую страницу в Telegram по команде `/samples`.

[Указатель исходных модулей и классов](CATALOG.md) поможет подобрать заготовки для конкретной подсистемы.

## Core

| Что нужно | Заготовка |
| --- | --- |
| Модель SQLAlchemy и DAO | [Модель](core/app/db/models/sample.py.tpl), [DAO](core/app/db/dao/sample.py.tpl) |
| Схемы ответа и запроса | [Ответы](core/app/validate/api/sample.py.tpl), [запрос на создание](core/snippets/dto.py.tpl) |
| Логика, сервис и маршруты | [Логика](core/app/logic/sample.py.tpl), [сервис](core/app/service/sample.py.tpl), [маршруты](core/app/api/endpoints/sample.py.tpl) |
| Ошибка API | [Исключение](core/app/exception/sample.py.tpl) |
| Миграция и фоновая работа с БД | [Миграция](core/snippets/migration.py.tpl), [задача через get_dao](core/snippets/session-task.py.tpl) |
| Настройки | [Модель настроек](core/snippets/setting.py.tpl), [JSON-метаданные](core/snippets/setting-metadata.json.tpl) |
| Расширения FastAPI | [Зависимость](core/snippets/dependency.py.tpl), [middleware](core/snippets/middleware.py.tpl) |

1. Скопируйте файлы из `core/app/` в `oldneal-core/app/` с сохранением вложенных путей. Снимите суффикс `.tpl` и переименуйте `Sample` и `sample` под свою сущность.
2. В `app/db/dao/models.py` импортируйте DAO и добавьте `self.sample = SampleDAO(self.session)` в `DAO.__init__`. Для обнаружения модели при генерации миграций добавьте импорт в `alembic/env.py`.
3. Создайте ревизию Alembic для новой таблицы. При использовании заготовки подставьте ID ревизии и её родителя. Имя таблицы совпадает с именем класса модели по правилу `Base.__tablename__`.
4. Импортируйте роутер в `app/api/endpoints/main.py` и подключите к `base_router`. Пример содержит `GET /samples` и `GET /samples/{sample_id}`. Первый маршрут принимает нулевой индекс страницы.
5. Для настроек разместите класс в `app/logic/setting/` и добавьте его параметры в секцию `types` файла `app/logic/setting/metadata.json`. Метаданные и поля класса должны иметь одинаковые ключи.

## Telegram

| Что нужно | Заготовка |
| --- | --- |
| Вызов Core и отправка ответа | [Логика](telegram/app/logic/sample.py.tpl), [сервис](telegram/app/service/sample.py.tpl) |
| Команда и callback | [Роутер](telegram/app/tg/handlers/sample.py.tpl), [callback](telegram/app/tg/callback/sample.py.tpl), [клавиатура](telegram/app/tg/buttons/sample.py.tpl) |
| Тексты | [Форматирование](telegram/app/tg/text/sample.py.tpl), [варианты из файла](telegram/snippets/message-variants.txt.tpl), [выбор варианта](telegram/snippets/file-messages.py.tpl), [rich-кнопка](telegram/snippets/rich-button.py.tpl) |
| Аргументы и многошаговый ввод | [Аргумент команды](telegram/snippets/args.py.tpl), [состояние](telegram/snippets/fsm-state.py.tpl), [класс FSM](telegram/snippets/fsm-utils.py.tpl), [обработчик ввода](telegram/snippets/fsm-handler.py.tpl) |
| Общие компоненты | [Deep link](telegram/snippets/deep-link.py.tpl), [middleware](telegram/snippets/middleware.py.tpl), [ошибка бота](telegram/snippets/exception.py.tpl), [локальный DTO](telegram/snippets/dto.py.tpl), [расширение DTO Core](telegram/snippets/core-dto.py.tpl) |

1. После добавления маршрутов в Core обновите клиент из OpenAPI по команде в `oldneal-tg/app/core/MANIFEST.md`. Пример использует операцию `sample_list` и ответ `AnswerSamples`.
2. Скопируйте файлы из `telegram/app/` в `oldneal-tg/app/` с сохранением вложенных путей и снимите суффикс `.tpl`. Подключите `sample_router` в `app/tg/handlers/main.py`. Выберите уникальные имена команды и callback-префикса.
3. При добавлении FSM перенесите классы в `app/tg/fsm/state.py` и `app/tg/fsm/utils.py`. Задайте `fsm_class = SampleFSM` в сервисе, добавьте обработчик в роутер и вызовите `await service.fsm.set_state(SampleState.search)` при входе в сценарий.
4. Для вариативного текста сохраните пример как `app/tg/text/templates/sample.txt`. Каждая строка содержит один вариант сообщения.

## Для обоих репозиториев

- [Redis-хранилище](shared/app/redis/sample.py.tpl) использует `BaseStore`. Добавьте экземпляр в `Store.__init__` нужного репозитория, если обращаетесь к нему через общий `store`.
- [Логирование](shared/snippets/logging.py.tpl) использует общий `botlog` и передаёт контекст операции отдельным полем.
