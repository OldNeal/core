from app.db.dao.base import BaseDAO
from app.db.models.newspaper import ReaderDB
from sqlalchemy import select
from sqlalchemy.orm import selectinload


class ReaderDAO(BaseDAO[ReaderDB]):
    model = ReaderDB
    load = [selectinload(model.user)]

    async def query_by_user_id(self, user_id: int):
        return await self.find_one_or_none({'user_id':user_id})

    async def get_owner(self, organ_id: int):
        return await self.find_one_or_none({'news_paper_id':organ_id, 'rank':0})

    async def get_members(self, organ_id: int):
        return await self.find_all({'news_paper_id':organ_id})

    async def get_readers_by_paper_id_paginated(
        self,
        news_paper_id: int,
        page: int | None = None,
        per_page: int = 5,
    ):
        query = (
            select(self.model)
            .where(self.model.news_paper_id == news_paper_id)
            .order_by(self.model.rank, self.model.user_id)
        )
        if self.load:
            query = query.options(*self.load)
        return await self.paginate(query, page, per_page)
