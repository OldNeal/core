from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from app.constants import ACHIEVEMENT_POINTS_TAG
from app.db.dao.base import BaseDAO
from app.db.models.achievement import AchievementWalletDB, UserAchievementDB
from app.db.models.beyonder import AdvancementDB, BeyonderDB, SequenceDB
from app.db.models.item import InventoryDB, ItemDB, ItemSketchDB


class AchievementDAO(BaseDAO[UserAchievementDB]):
    model = UserAchievementDB

    async def showcase(self, user_id: int):
        statement = (select(self.model.achievement_code, self.model.showcase_position)
                     .where(self.model.user_id == user_id, self.model.showcase_position.is_not(None))
                     .order_by(self.model.showcase_position))
        return (await self.session.execute(statement)).all()

    async def lock_history_awards(self):
        await self.session.execute(select(func.pg_advisory_xact_lock(1869638764, 1)))

    async def personal_history(self, user_id: int):
        event = AdvancementDB
        reached = select(event.id).where(event.user_id == user_id, event.new_seq_id.is_not(None),
                                         event.operation.in_(('add', 'up', 'manual')))
        fourth = (select(event.id).join(SequenceDB, SequenceDB.id == event.new_seq_id)
                  .where(event.user_id == user_id, event.new_ga_id.is_(None), SequenceDB.number == 4,
                         event.operation.in_(('add', 'up', 'manual'))))
        current = await self.session.scalar(select(BeyonderDB).where(BeyonderDB.user_id == user_id))
        return (
            current is not None or bool(await self.session.scalar(select(reached.exists()))),
            (current is not None and current.ga_id is None and current.seq.number == 4)
            or bool(await self.session.scalar(select(fourth.exists()))),
        )

    @staticmethod
    def history_evidence(is_ga: bool):
        event = AdvancementDB
        scope = event.new_ga_id if is_ga else SequenceDB.path_id
        condition = event.new_ga_id.is_not(None) if is_ga else (
            event.new_ga_id.is_(None) & (SequenceDB.number == 0)
        )
        statement = (select(event.user_id, scope.label('scope_id'), event.occurred_at, event.id)
                     .join(SequenceDB, SequenceDB.id == event.new_seq_id)
                     .where(condition, event.operation.in_(('add', 'up', 'manual'))))
        if not is_ga:
            prior = (select(event.user_id, SequenceDB.path_id, event.occurred_at, event.id)
                     .join(SequenceDB, SequenceDB.id == event.old_seq_id)
                     .where(SequenceDB.number == 0, event.old_ga_id.is_(None),
                            event.new_ga_id.is_not(None), event.operation.in_(('up', 'manual'))))
            statement = statement.union_all(prior)
        return statement.subquery()

    async def history_events(self, is_ga: bool):
        evidence = self.history_evidence(is_ga)
        statement = select(evidence.c.user_id, evidence.c.scope_id).order_by(
            evidence.c.occurred_at, evidence.c.id,
        )
        return (await self.session.execute(statement)).all()

    async def first_history_user(self, is_ga: bool, scope_id: int | None):
        evidence = self.history_evidence(is_ga)
        first = select(evidence.c.user_id).order_by(evidence.c.occurred_at, evidence.c.id).limit(1)
        if scope_id is not None:
            first = first.where(evidence.c.scope_id == scope_id)
        return await self.session.scalar(first)

    async def code_exists(self, code: str) -> bool:
        statement = select(self.model.id).where(self.model.achievement_code == code)
        return bool(await self.session.scalar(select(statement.exists())))

    async def points_balance(self, user_id: int) -> int:
        return await self.session.scalar(
            select(func.coalesce(func.sum(ItemDB.quantity), 0))
            .join(InventoryDB, InventoryDB.id == ItemDB.inventory_id)
            .join(ItemSketchDB, ItemSketchDB.id == ItemDB.sketch_id)
            .where(InventoryDB.user_id == user_id, ItemSketchDB.tag == ACHIEVEMENT_POINTS_TAG)
        )

    async def has_achievement_data(self, user_id: int) -> bool:
        collection = select(self.model.id).where(self.model.user_id == user_id)
        wallet = select(AchievementWalletDB.id).where(AchievementWalletDB.user_id == user_id)
        return bool(await self.session.scalar(select(collection.exists() | wallet.exists())))

    async def award(self, user_id: int, candidates: dict[str, int]) -> set[str]:
        if not candidates:
            return set()
        statement = (
            insert(self.model)
            .values([
                {'user_id': user_id, 'achievement_code': code, 'points': points}
                for code, points in sorted(candidates.items())
            ])
            .on_conflict_do_nothing(index_elements=['user_id', 'achievement_code'])
            .returning(self.model.achievement_code)
        )
        return set(await self.session.scalars(statement))

    async def total_earned(self, user_id: int) -> int:
        return await self.session.scalar(
            select(AchievementWalletDB.total_earned).where(AchievementWalletDB.user_id == user_id)
        ) or 0

    async def record_points(self, user_id: int, points: int, *, spent: bool = False):
        wallet = AchievementWalletDB
        column = 'total_spent' if spent else 'total_earned'
        await self.session.execute(
            insert(wallet).values(user_id=user_id, **{column: points})
            .on_conflict_do_update(index_elements=['user_id'], set_={
                column: getattr(wallet, column) + points,
                'updated_at': func.now(),
            })
        )
