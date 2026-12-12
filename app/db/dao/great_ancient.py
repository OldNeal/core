from app.db.dao.base import BaseDAO
from app.db.models.beyonder import PathDB, GreatAncientDB
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import select, func, or_
from sqlalchemy.orm import selectinload


class GreatAncientDAO(BaseDAO[GreatAncientDB]):
    model = GreatAncientDB
    load = [selectinload(model.paths).selectinload(PathDB.sequence_datas)]

    async def ordered(self):
        return list(await self.session.scalars(select(self.model).order_by(self.model.id)))

    async def get_by_group(self, group: str):
        query = select(self.model).where(self.model.group == group).order_by(self.model.id)
        result = await self.session.execute(query)
        return result.scalars().all()

    async def query_by_name(self, name: str):
        try:
            query = select(self.model).where(self.model.name.ilike(name))
            if self.load and len(self.load) > 0:
                query = query.options(*self.load)
            result = await self.session.execute(query)
            record = result.scalars().first()
            return record
        except SQLAlchemyError as e:
            raise

    async def search_by_name(self, name: str):
        try:
            query = select(self.model).where(or_(*[func.lower(self.model.name).contains(f'%{n}%') for n in name.split(' ')]))
            if self.load and len(self.load) > 0:
                query = query.options(*self.load)
            result = await self.session.execute(query)
            record = result.scalars().all()
            return record
        except SQLAlchemyError as e:
            raise

    async def search_by_name_paginated(
        self,
        name: str,
        page: int | None = None,
        per_page: int = 5,
    ):
        query = select(self.model).where(or_(*[
            func.lower(self.model.name).contains(f'%{term}%')
            for term in name.split(' ')
        ])).order_by(self.model.id)
        if self.load:
            query = query.options(*self.load)
        return await self.paginate(query, page, per_page)

    async def gropus(self):
        try:
            query = select(self.model.group)
            if self.load and len(self.load) > 0:
                query = query.options(*self.load)
            result = await self.session.execute(query)
            record = result.scalars().all()
            return list(set(record))
        except SQLAlchemyError as e:
            raise

    async def groups_paginated(self, page: int | None = None, per_page: int = 5):
        query = select(self.model.group).distinct().order_by(self.model.group)
        count_query = select(func.count()).select_from(
            select(self.model.group).distinct().subquery()
        )
        count = await self.session.scalar(count_query) or 0
        if page is not None:
            query = query.offset(page * per_page).limit(per_page)
        result = await self.session.execute(query)
        return list(result.scalars().all()), count
