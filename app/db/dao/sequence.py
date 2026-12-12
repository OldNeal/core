from app.db.dao.base import BaseDAO
from app.db.models.beyonder import SequenceDB
from sqlalchemy import select, func, or_


class SequenceDAO(BaseDAO[SequenceDB]):
    model = SequenceDB

    async def query_by_name(self, name: str):
        return await self.find_one_or_none({'name':name})

    async def query_by_path_id(self, path_id: int, number: int):
        return await self.find_one_or_none({'path_id':path_id, 'number':number})

    async def query_many_by_path_id(self, path_id: int):
        return await self.find_all({'path_id':path_id})

    async def search_by_name_paginated(
        self,
        name: str,
        page: int | None = None,
        per_page: int = 5,
    ):
        terms = [term for term in name.casefold().split() if term]
        query = select(self.model)
        if terms:
            query = query.where(or_(*[
                func.lower(self.model.name).contains(term)
                for term in terms
            ]))
        query = query.order_by(self.model.path_id, self.model.number, self.model.id)
        if self.load:
            query = query.options(*self.load)
        return await self.paginate(query, page, per_page)

    async def query_many_by_path_id_paginated(
        self,
        path_id: int,
        page: int | None = None,
        per_page: int = 5,
    ):
        query = (
            select(self.model)
            .where(self.model.path_id == path_id)
            .order_by(self.model.number, self.model.id)
        )
        if self.load:
            query = query.options(*self.load)
        return await self.paginate(query, page, per_page)
