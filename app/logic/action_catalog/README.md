# Каталог действий

Ядро читает `metadata.json` при запуске. После изменений перезапустите ядро.
В `defaults` задаются название, описание и цена медитации за одно очко безумия.
Изучение метода действия расходует одно очко активности за одно очко изучения.
У этих двух действий фиксированные коды и обработчики.

В `abilities` ключом служит код способности. Укажите доступные Последовательности
в `sequences` (от 0 до 9) и при необходимости ID Путей в `path_ids`.
Для `meditate` цена указана за одно очко безумия, для `grant_buff` — за применение.
Эффект должен быть описан в соседнем `buff_catalog/metadata.json` и поддерживать
личную выдачу. В `buff` можно задать `magnitude`, `duration_seconds` и `uses`.
Пример записи в `abilities` для уже определённого эффекта `focus`.

```json
{
  "concentration": {
    "name": "Концентрация",
    "description": "Усиливает награду за следующий правильный ответ.",
    "handler": "grant_buff",
    "price": 20,
    "sequences": [9, 8],
    "path_ids": [2],
    "buff": {"definition": "focus", "uses": 1}
  }
}
```

В `items` первый ключ — тег предмета, второй — код действия. Запись из
`ItemSketchDB.actions` с тем же кодом имеет приоритет. Обязательное поле
`button_text` задаёт текст кнопки в Telegram и Discord. Можно указать
`button_emoji`, `description` и `arguments`. Обработчик по умолчанию совпадает
с кодом. Поддерживаются `restore_activity_limit`, `restore_question_limit`,
`restore_llm_limit`, `send_notification`, `grant_buff` и `remove_buff`.

```json
{
  "potion": {
    "drink": {
      "button_text": "Выпить",
      "handler": "restore_activity_limit",
      "points": 50
    }
  }
}
```

## API

`GET /actions` возвращает действия персонажа и его предметов. Для предметов
указаны ID и количество в каждой стопке. Условия применения проверяются при
выполнении, включая состояние лимитов и наличие подходящих эффектов.

Примеры тела запроса `POST /actions/execute` для разных источников.

```json
{"code": "meditate", "points": 2}
```

```json
{"code": "study_method_action", "points": 0}
```

```json
{"code": "concentration"}
```

```json
{"code": "drink", "item": {"item_id": 12, "stack_id": 3, "quantity": 1}}
```

Нулевое значение при изучении возвращает текущие данные без расхода.
Ответ содержит `code`, `source` и `result`. Для всех действий через
`/actions/execute` заголовок `request_id` позволяет повторить
тот же запрос без повторного расхода ресурсов. Для нового применения используйте
новый идентификатор.
