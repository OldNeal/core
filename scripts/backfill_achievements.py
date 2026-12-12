import argparse
import asyncio

from sqlalchemy import select

from app.api.depends.session import run_transaction_callbacks
from app.db.base import async_session_maker
from app.db.dao.models import DAO
from app.db.decor import get_dao
from app.db.models.main import UserDB
from app.exception.base import UserDontFind
from app.service.achievement import AchievementService


@get_dao(commit=False)
async def read_user_ids(batch_size: int, after_user_id: int, *, dao: DAO) -> list[int]:
    statement = select(UserDB.id).where(UserDB.id > after_user_id).order_by(UserDB.id).limit(batch_size)
    return list(await dao.session.scalars(statement))


async def backfill(batch_size: int, after_user_id: int) -> int:
    processed = 0
    while True:
        user_ids = await read_user_ids(batch_size, after_user_id)
        if not user_ids:
            return processed
        for user_id in user_ids:
            async with async_session_maker() as session:
                try:
                    await AchievementService(session).backfill_user(user_id)
                except UserDontFind:
                    # An account may be removed between page selection and locking.
                    continue
                await session.commit()
                await run_transaction_callbacks(session, 'after_commit')
                processed += 1
        after_user_id = user_ids[-1]
        print(f'Обработано пользователей: {processed}. Последний ID: {after_user_id}.', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Восстановить исторические метрики и выдать достижения')
    parser.add_argument('--batch-size', type=int, default=100)
    parser.add_argument('--after-user-id', type=int, default=0)
    args = parser.parse_args()
    if args.batch_size <= 0 or args.after_user_id < 0:
        parser.error('Размер пакета должен быть положительным, ID должен быть неотрицательным')
    asyncio.run(backfill(args.batch_size, args.after_user_id))
