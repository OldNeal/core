"""Award achievements from the prepared history: python -m scripts.award_history_achievements."""

import asyncio
from collections import defaultdict
from functools import partial

from sqlalchemy import select

from app.api.depends.session import run_transaction_callbacks
from app.db.base import async_session_maker
from app.db.dao.models import DAO
from app.db.models.achievement import UserAchievementDB
from app.db.models.main import UserDB
from app.logging.base import botlog
from app.logic.achievement_catalog.catalog import HISTORY_ACHIEVEMENTS, scoped_history_achievements
from app.logic.achievement_history import HistoryAchievementLogic


async def main():
    print('Начинаю сверку и выдачу исторических достижений', flush=True)
    async with async_session_maker() as session:
        dao = DAO(session)
        print('Блокирую параллельную выдачу исторических достижений', flush=True)
        await dao.achievement.lock_history_awards()
        if await session.scalar(select(UserDB.id).where(UserDB.advancement_restored.is_(False)).limit(1)) is not None:
            raise RuntimeError('Сначала выполните импорт истории всех игроков')
        definitions = {entry.code: entry for entry in HISTORY_ACHIEVEMENTS}
        paths, ancients = scoped_history_achievements(
            await dao.path.ordered(), await dao.greatancient.ordered(),
        )
        awards = defaultdict(dict)
        winners = {}
        personal_logic = HistoryAchievementLogic(session)
        print('Загружаю игроков и сверяю персональные исторические достижения', flush=True)
        user_ids = list(await session.scalars(select(UserDB.id).order_by(UserDB.id)))
        print(f'Игроков для сверки: {len(user_ids)}', flush=True)
        for index, user_id in enumerate(user_ids, start=1):
            await dao.user.lock_inventories(user_id)
            await personal_logic.reconcile_personal(user_id)
            if index % 100 == 0 or index == len(user_ids):
                print(f'Сверка достижений: обработано {index}/{len(user_ids)} игроков', flush=True)
        print('Определяю первых игроков и кандидатов на исторические достижения', flush=True)
        for is_ga, personal, global_code in (
            (False, 'first_zero', 'world_first_zero'),
            (True, 'first_ga', 'world_first_ga'),
        ):
            groups = ancients if is_ga else paths
            events = await dao.achievement.history_events(is_ga)
            if not events:
                continue
            winner = events[0].user_id
            winners[global_code] = winner
            awards[winner][global_code] = definitions[global_code].points
            for user_id, scope_id in events:
                awards[user_id][personal] = definitions[personal].points
                entry = groups.get(scope_id)
                if entry is not None and entry.code not in winners:
                    winners[entry.code] = user_id
                    awards[user_id][entry.code] = entry.points

        if winners:
            previous = await session.execute(select(UserAchievementDB.achievement_code, UserAchievementDB.user_id)
                .where(UserAchievementDB.achievement_code.in_(winners)))
            for code, user_id in previous:
                if winners[code] != user_id:
                    raise RuntimeError(f'Первый игрок для {code} изменился; начисление остановлено')
        print(f'Игроков с кандидатами на выдачу: {len(awards)}', flush=True)
        for index, (user_id, candidates) in enumerate(sorted(awards.items()), start=1):
            await dao.user.lock_inventories(user_id)
            awarded = await personal_logic.award(user_id, candidates)
            for code in sorted(awarded):
                session.info.setdefault('after_commit', []).append(
                    partial(botlog.achievement_award, user_id, code, candidates[code]))
            if awarded:
                print(f'Игрок {user_id}: выданы {", ".join(sorted(awarded))}', flush=True)
            if index % 100 == 0 or index == len(awards):
                print(f'Выдача достижений: обработано {index}/{len(awards)} игроков', flush=True)
        print('Сохраняю выдачу достижений', flush=True)
        await session.commit()
        await run_transaction_callbacks(session, 'after_commit')


if __name__ == '__main__':
    asyncio.run(main())
