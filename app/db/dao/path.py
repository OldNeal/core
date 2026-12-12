from app.db.dao.base import BaseDAO
from app.db.models.beyonder import PathDB, SequenceDB, GreatAncientDB
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import select, func, or_
from sqlalchemy.orm import selectinload


class PathDAO(BaseDAO[PathDB]):
    model = PathDB
    load = [selectinload(model.sequence_datas)]

    async def ordered(self):
        return list(await self.session.scalars(select(self.model).order_by(self.model.id)))

    async def query_by_group(self, group: str):
        try:
            query = select(self.model).join(GreatAncientDB).filter_by(group=group)
            if self.load and len(self.load) > 0:
                query = query.options(*self.load)
            result = await self.session.execute(query)
            record = result.scalars().all()
            return record
        except SQLAlchemyError as e:
            raise

    async def query_by_name(self, name: str):
        try:
            query = select(self.model).join(SequenceDB).where(SequenceDB.name.ilike(name))
            if self.load and len(self.load) > 0:
                query = query.options(*self.load)
            result = await self.session.execute(query)
            record = result.scalars().first()
            return record
        except SQLAlchemyError as e:
            raise

    async def search_by_name(self, name: str):
        try:
            query = select(self.model).join(SequenceDB).where(or_(*[func.lower(SequenceDB.name).contains(f'%{n}%') for n in name.lower().split(' ')]))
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
        query = (
            select(self.model)
            .join(SequenceDB)
            .where(or_(*[
                func.lower(SequenceDB.name).contains(f'%{term}%')
                for term in name.lower().split(' ')
            ]))
            .distinct()
            .order_by(self.model.id)
        )
        if self.load:
            query = query.options(*self.load)
        return await self.paginate(query, page, per_page)

    async def query_many_by_ga_id(self, ga_id: int):
        return await self.find_all({'ga_id':ga_id})

    async def query_many_by_ga_id_paginated(
        self,
        ga_id: int,
        page: int | None = None,
        per_page: int = 5,
    ):
        query = (
            select(self.model)
            .where(self.model.ga_id == ga_id)
            .order_by(self.model.id)
        )
        if self.load:
            query = query.options(*self.load)
        return await self.paginate(query, page, per_page)

    async def neighbor_paths(self, ga_id: int):
        try:
            query = select(func.count()).select_from(self.model).filter_by(ga_id=ga_id)
            result = await self.session.scalar(query)
            return result or 0
        except SQLAlchemyError as e:
            raise
