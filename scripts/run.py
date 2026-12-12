"""Import histories, backfill regular achievements, and award history achievements."""

import asyncio

from scripts.award_history_achievements import main as award_history_achievements
from scripts.backfill_achievements import backfill
from scripts.import_histories import main as import_histories


async def main():
    print('Шаг 1/3: импорт истории игроков и организаций', flush=True)
    await import_histories()

    print('Шаг 2/3: восстановление метрик и выдача обычных достижений', flush=True)
    processed = await backfill(batch_size=100, after_user_id=0)
    print(f'Обычные достижения обработаны для {processed} игроков', flush=True)

    print('Шаг 3/3: выдача исторических достижений', flush=True)
    await award_history_achievements()

    print('Импорт истории, восстановление метрик и выдача достижений завершены', flush=True)


if __name__ == '__main__':
    asyncio.run(main())
