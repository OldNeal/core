from app.db.dao.base import BaseDAO
from app.db.models.organ import MemberDB
from sqlalchemy import select


class MemberDAO(BaseDAO[MemberDB]):
    model = MemberDB

    async def get_organ_id(self, user_id: int) -> int | None:
        return await self.session.scalar(select(MemberDB.organ_id).where(MemberDB.user_id == user_id))

    async def query_by_user_id(self, user_id: int):
        return await self.find_one_or_none({'user_id':user_id})

    async def get_owner(self, organ_id: int):
        return await self.find_one_or_none({'organ_id':organ_id, 'rank':0})

    async def get_members(self, organ_id: int):
        return await self.find_all({'organ_id':organ_id})
