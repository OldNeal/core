import asyncio
from datetime import UTC, datetime

from app.db.dao.models import DAO
from app.db.decor import get_dao
from app.db.models.beyonder import MadnessClockDB
from app.logging.base import botlog
from app.logic.beyonder import BeyonderLogic
from app.logic import beyonder_madness as madness
from app.logic.beyonder_madness import CHECK_INTERVAL, DAY
from app.logic.buff import BuffEngine


@get_dao()
async def restore_madness_effects(*, dao: DAO, progress=None):
    """Восстановить эффекты безумия для существующих игроков."""
    await dao.achievement.lock_history_awards()
    engine = BuffEngine(dao.session)
    users = (await dao.beyonder.madness_players()).all()
    total = len(users)
    if progress is not None:
        progress(0, total)
    for index, user in enumerate(users, 1):
        await madness.sync_daily_effects(engine, user)
        if progress is not None:
            progress(index, total)


@get_dao(transaction_callbacks=True)
async def process_madness_day(now: datetime, *, dao: DAO) -> bool:
    # Продвижение и понижение используют ту же блокировку, включая проверку занятости 0-й.
    await dao.achievement.lock_history_awards()
    clock = await dao.beyonder.madness_clock()
    if clock is None:
        dao.session.add(MadnessClockDB(id=1, last_tick=now, elapsed_days=0))
        return False
    tick = clock.last_tick.astimezone(UTC) + DAY
    if tick > now:
        return False
    clock.elapsed_days += 1
    await BeyonderLogic(dao.session).madness_day(tick, check=clock.elapsed_days % CHECK_INTERVAL == 0)
    clock.last_tick = tick
    return True


async def catch_up_madness():
    now = datetime.now(UTC)
    while await process_madness_day(now):
        pass


async def run_madness():
    while True:
        await asyncio.sleep(30)
        try:
            await catch_up_madness()
        except Exception:
            botlog.logger.exception('Ошибка при суточном расчёте безумия')
