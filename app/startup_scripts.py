"""Реестр задач, выбираемых переменной STARTUP_SCRIPTS через запятую."""
import inspect
import json
from collections.abc import Awaitable, Callable

from app.logging.base import botlog
from config import settings
from scripts.count_activity_points import count_points


async def restore_activity_points(apply: bool = True) -> None:
    if not isinstance(apply, bool):
        raise ValueError('apply должен быть true или false')
    total, users, previous = await count_points(apply=apply)
    if apply:
        botlog.logger.info(f'Статистика очков активности восстановлена: {previous} -> {total}; игроков: {users}')
    else:
        botlog.logger.info(f'Заработано очков по метрикам: {total}; игроков: {users}')


STARTUP_SCRIPTS: dict[str, Callable[..., Awaitable[None]]] = {
    'count_activity_points': restore_activity_points,
}


async def run_startup_scripts() -> None:
    names = [name.strip() for name in settings.STARTUP_SCRIPTS.split(',') if name.strip()]
    unknown = set(names) - STARTUP_SCRIPTS.keys()
    if unknown:
        raise ValueError(f'Неизвестные стартовые скрипты: {", ".join(sorted(unknown))}')
    if len(names) != len(set(names)):
        raise ValueError('Стартовый скрипт указан более одного раза')
    try:
        arguments = json.loads(settings.STARTUP_SCRIPT_ARGS)
    except (ValueError, TypeError) as error:
        raise ValueError('STARTUP_SCRIPT_ARGS должен содержать JSON-объект') from error
    if not isinstance(arguments, dict):
        raise ValueError('STARTUP_SCRIPT_ARGS должен содержать JSON-объект')
    unused = arguments.keys() - set(names)
    if unused:
        raise ValueError(f'Аргументы заданы для невыбранных скриптов: {", ".join(sorted(unused))}')
    for name in names:
        kwargs = arguments.get(name, {})
        if not isinstance(kwargs, dict):
            raise ValueError(f'Аргументы скрипта {name} должны быть JSON-объектом')
        try:
            inspect.signature(STARTUP_SCRIPTS[name]).bind(**kwargs)
        except TypeError as error:
            raise ValueError(f'Некорректные аргументы скрипта {name}: {error}') from error
    for name in names:
        script = STARTUP_SCRIPTS[name]
        botlog.logger.info(f'Запуск стартового скрипта: {name}')
        try:
            await script(**arguments.get(name, {}))
        except Exception:
            botlog.logger.exception(f'Ошибка стартового скрипта: {name}')
            raise
        botlog.logger.info(f'Стартовый скрипт завершён: {name}')
