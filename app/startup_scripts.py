"""Реестр задач, выбираемых переменной STARTUP_SCRIPTS через запятую."""
import asyncio
import inspect
import json
from collections.abc import Awaitable, Callable
from pathlib import Path

from app.logging.base import botlog
from config import settings
from scripts.count_activity_points import count_points, save_points


async def restore_activity_points(logs_dir: str | None = None, apply: bool = True) -> None:
    if logs_dir is not None and (not isinstance(logs_dir, str) or not logs_dir.strip()):
        raise ValueError('logs_dir должен быть непустой строкой')
    if not isinstance(apply, bool):
        raise ValueError('apply должен быть true или false')
    logs = Path(logs_dir) if logs_dir is not None else Path(__file__).resolve().parent.parent / 'logs'
    if not logs.is_dir():
        raise ValueError(f'Каталог логов не найден: {logs}')
    total, records, invalid, files = await asyncio.to_thread(count_points, logs)
    if not files or not records or invalid:
        raise ValueError(f'Невозможно восстановить очки: файлов {files}, начислений {records}, ошибок {invalid}')
    if apply:
        previous = await save_points(total)
        botlog.logger.info(f'Статистика очков активности восстановлена: {previous} -> {total}')
    else:
        botlog.logger.info(f'Заработано очков: {total}; начислений: {records}; файлов: {files}')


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
