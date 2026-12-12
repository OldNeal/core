from app.db.dao.base import BaseDAO
from app.db.models.beyonder import AdvancementDB, PathDB, SequenceDB
from sqlalchemy import select
from sqlalchemy.orm import joinedload


class AdvancementDAO(BaseDAO[AdvancementDB]):
    model = AdvancementDB

    async def existing_events(self, user_id: int):
        statement = select(
            AdvancementDB.operation, AdvancementDB.old_seq_id,
            AdvancementDB.new_seq_id, AdvancementDB.occurred_at,
        ).where(AdvancementDB.user_id == user_id)
        return (await self.session.execute(statement)).all()
    load = [
        joinedload(model.old_seq).joinedload(SequenceDB.path).joinedload(PathDB.god),
        joinedload(model.new_seq).joinedload(SequenceDB.path).joinedload(PathDB.god),
    ]

    async def list_for_user(self, user_id: int, page: int, per_page: int):
        query = (
            select(self.model)
            .options(*self.load)
            .where(self.model.user_id == user_id)
            .order_by(self.model.occurred_at.desc(), self.model.id.desc())
        )
        return await self.paginate(query, page, per_page)
