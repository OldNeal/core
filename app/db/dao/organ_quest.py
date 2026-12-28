from datetime import date

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.db.dao.base import BaseDAO
from app.db.models.organ import MemberDB, OrganDB, OrganQuestProgressDB, OrganQuestWeekDB


class OrganQuestDAO(BaseDAO[OrganQuestProgressDB]):
    model = OrganQuestProgressDB

    async def week(self, start: date) -> OrganQuestWeekDB | None:
        return await self.session.scalar(select(OrganQuestWeekDB).where(OrganQuestWeekDB.week_start == start))

    async def create_week(self, start: date, values: dict) -> OrganQuestWeekDB:
        statement = insert(OrganQuestWeekDB).values(week_start=start, **values)
        await self.session.execute(statement.on_conflict_do_nothing(index_elements=['week_start']))
        return await self.week(start)

    async def member_organs(self, user_ids: list[int]) -> dict[int, OrganDB]:
        # A question can reward both the author and the player. Lock organizations in a fixed order.
        query = (
            select(MemberDB.user_id, OrganDB)
            .join(OrganDB, OrganDB.id == MemberDB.organ_id)
            .where(MemberDB.user_id.in_(user_ids))
            .order_by(OrganDB.id)
            .with_for_update(of=OrganDB, key_share=True)
            .execution_options(populate_existing=True)
        )
        return dict((await self.session.execute(query)).all())

    async def ranking(self, week_id: int, page: int, per_page: int):
        query = (
            select(self.model)
            .where(self.model.week_id == week_id)
            .order_by(self.model.points.desc(), self.model.progress.desc(), self.model.organ_id)
        )
        return await self.paginate(query, page, per_page)
