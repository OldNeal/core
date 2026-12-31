from datetime import datetime
from functools import partial

from sqlalchemy import DateTime, cast, select
from sqlalchemy.dialects.postgresql import insert

from app.db.dao.models import DAO
from app.db.decor import get_dao
from app.db.models.achievement import UserAchievementDB
from app.db.models.item import ItemSketchDB
from app.db.models.main import UserDB
from app.logic.achievement import AchievementLogic
from app.logic.achievement_catalog import ACHIEVEMENT_CATALOG
from app.logic.organ_quest import MOSCOW


MIDNIGHT = datetime(2027, 1, 1, tzinfo=MOSCOW)
ACHIEVEMENT = next(entry for entry in ACHIEVEMENT_CATALOG if entry.code == 'new_year_2027')
SNOW_GLOBE = {
    'name': 'Снежный шар 2027',
    'tag': 'snow_globe_2027',
    'hash': '1de6b2b3382441a4b83a5ce8b0032027',
    'description': 'Под стеклом кружится снег, а часы на башне OldNeal навсегда остановились на полуночи 1 января 2027 года.',
    'emodzi': '🔮',
    'parameters': {
        'usable': False,
        'consumable': False,
        'transferable': False,
    },
}


@get_dao()
async def pending_recipients(*, dao: DAO) -> list[int]:
    await dao.session.execute(
        insert(ItemSketchDB).values(**SNOW_GLOBE).on_conflict_do_nothing(index_elements=['tag'])
    )
    awarded = select(UserAchievementDB.id).where(
        UserAchievementDB.user_id == UserDB.id,
        UserAchievementDB.achievement_code == ACHIEVEMENT.code,
    ).exists()
    # created_at stores the database session's local time without a timezone.
    query = select(UserDB.id).where(
        cast(UserDB.created_at, DateTime(timezone=True)) < MIDNIGHT,
        UserDB.is_ban.is_(False),
        ~awarded,
    ).order_by(UserDB.id)
    return list(await dao.session.scalars(query))


@get_dao(transaction_callbacks=True)
async def award_recipient(user_id: int, *, dao: DAO) -> None:
    if not await dao.user.lock_inventories(user_id):
        return
    logic = AchievementLogic(dao.session)
    # The unique achievement record and both inventory credits share one transaction.
    if await logic.award(user_id, {ACHIEVEMENT.code: ACHIEVEMENT.points}):
        dao.session.info['after_commit'].append(
            partial(logic.botlog.achievement_award, user_id, ACHIEVEMENT.code, ACHIEVEMENT.points)
        )


async def pay_new_year() -> None:
    if datetime.now(MOSCOW) < MIDNIGHT:
        return
    for user_id in await pending_recipients():
        await award_recipient(user_id)
