"""Суммировать заработанные очки: python -m scripts.count_activity_points [путь_к_logs]."""
import argparse
import asyncio
import json
import sys
from pathlib import Path
from zipfile import BadZipFile, ZipFile


def count_points(logs_dir: Path) -> tuple[int, int, int, int]:
    total = records = invalid = files = 0
    seen = set()
    for category in ('user', 'activtiy'):
        directory = logs_dir / category
        if not directory.is_dir():
            continue
        for path in sorted(directory.iterdir()):
            name = path.name.casefold()
            if not path.is_file() or not name.startswith(('get activity points_', 'get activity points.')):
                continue
            if not name.endswith(('.log', '.log.zip')):
                continue
            files += 1
            try:
                if name.endswith('.zip'):
                    with ZipFile(path) as archive:
                        for member in archive.infolist():
                            if not member.is_dir() and member.filename.casefold().endswith('.log'):
                                with archive.open(member) as stream:
                                    total, records, invalid = consume(stream, seen, total, records, invalid)
                else:
                    with path.open('rb') as stream:
                        total, records, invalid = consume(stream, seen, total, records, invalid)
            except (OSError, BadZipFile, RuntimeError) as error:
                raise ValueError(f'Не удалось прочитать {path}: {error}') from error
    return total, records, invalid, files


def consume(lines, seen, total, records, invalid):
    for line in lines:
        try:
            record = json.loads(line)['record']
            if record['level']['name'] != 'GET ACTIVITY POINTS':
                continue
            points = record['extra']['points']
            if isinstance(points, bool) or not isinstance(points, int):
                raise ValueError('Некорректное количество очков')
            if points <= 0:
                continue
            # Identical serialized records can appear in both a rotated log and its archive.
            identity = json.dumps(record, sort_keys=True, ensure_ascii=False)
            if identity in seen:
                continue
            seen.add(identity)
            total += points
            records += 1
        except (ValueError, KeyError, TypeError, UnicodeDecodeError):
            invalid += 1
    return total, records, invalid


async def save_points(total: int) -> int:
    from sqlalchemy import select

    from app.db.base import async_session_maker
    from app.db.models.item import ItemSketchDB

    async with async_session_maker() as session:
        async with session.begin():
            sketch = await session.scalar(
                select(ItemSketchDB).where(ItemSketchDB.tag == 'activity_point').with_for_update()
            )
            if sketch is None:
                raise ValueError('Шаблон предмета activity_point не найден в базе')
            previous = sketch.all_counts_all_time
            sketch.all_counts_all_time = total
        return previous


def main(apply: bool = False):
    parser = argparse.ArgumentParser(description='Подсчитать заработанные очки активности по логам')
    parser.add_argument('logs_dir', nargs='?', type=Path, default=Path(__file__).resolve().parent.parent / 'logs',
                        help='Каталог logs (по умолчанию — logs в корне проекта)')
    parser.add_argument('--apply', action='store_true', help='Записать сумму в статистику предмета activity_point')
    args = parser.parse_args()
    if not args.logs_dir.is_dir():
        parser.error(f'Каталог не найден: {args.logs_dir}')
    try:
        total, records, invalid, files = count_points(args.logs_dir)
    except ValueError as error:
        parser.exit(1, f'{error}\n')
    if not files:
        parser.exit(1, 'Файлы логов начисления очков не найдены.\n')
    print(f'Заработано очков: {total}; начислений: {records}; файлов: {files}')
    if invalid:
        print(f'Предупреждение: пропущено некорректных строк: {invalid}', file=sys.stderr)
    if args.apply or apply:
        if invalid or not records:
            parser.exit(1, 'Запись отменена: есть некорректные строки или не найдено начислений.\n')
        try:
            previous = asyncio.run(save_points(total))
        except ValueError as error:
            parser.exit(1, f'{error}\n')
        print(f'Сохранено в activity_point.all_counts_all_time: {previous} -> {total}')
    else:
        print('Для записи в базу используйте --apply. Логи могут содержать не всю историю.')


if __name__ == '__main__':
    main()
