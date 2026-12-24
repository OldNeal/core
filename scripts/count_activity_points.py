"""Пересчитать заработанные очки по метрикам: python -m scripts.count_activity_points [--apply]."""
import argparse
import asyncio

from sqlalchemy import func, select

from app.db.base import async_session_maker
from app.db.dao import models as _models  # Регистрирует все модели и связи перед запросом.
from app.db.models.achievement import UserMetricsDB
from app.db.models.item import ItemSketchDB


async def count_points(*, apply: bool = False) -> tuple[int, int, int | None]:
    async with async_session_maker() as session:
        async with session.begin():
            previous = None
            if apply:
                sketch = await session.scalar(
                    select(ItemSketchDB).where(ItemSketchDB.tag == 'activity_point').with_for_update()
                )
                if sketch is None:
                    raise ValueError('Шаблон предмета activity_point не найден в базе')
            result = await session.execute(select(
                func.count(UserMetricsDB.user_id),
                func.coalesce(func.sum(UserMetricsDB.message_points), 0)
                + func.coalesce(func.sum(UserMetricsDB.answer_points), 0)
                + func.coalesce(func.sum(UserMetricsDB.question_author_points), 0),
            ))
            users, total = result.one()
            total = int(total)
            if not users:
                raise ValueError('Метрики игроков не найдены; пересчёт отменён')
            if apply:
                previous = sketch.all_counts_all_time
                sketch.all_counts_all_time = total
            return total, users, previous


def main():
    parser = argparse.ArgumentParser(description='Подсчитать заработанные очки активности по метрикам игроков')
    parser.add_argument('--apply', action='store_true', help='Записать сумму в статистику предмета activity_point')
    args = parser.parse_args()
    try:
        total, users, previous = asyncio.run(count_points(apply=args.apply))
    except ValueError as error:
        parser.exit(1, f'{error}\n')
    print(f'Заработано очков по метрикам: {total}; игроков: {users}')
    if args.apply:
        print(f'Сохранено в activity_point.all_counts_all_time: {previous} -> {total}')
    else:
        print('Для записи в базу используйте --apply.')


if __name__ == '__main__':
    main()
