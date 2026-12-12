from app.db.dao.base import BaseDAO
from app.db.models.newspaper import NewsPaperDB, ReaderDB, EDITOR_RANK
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import select, func, or_
from sqlalchemy.orm import selectinload


class NewsPaperDAO(BaseDAO[NewsPaperDB]):
    model = NewsPaperDB
    load = [selectinload(model.readers), selectinload(model.readers).selectinload(ReaderDB.user)]

    async def search_by_name(self, name: str):
        try:
            query = select(self.model).where(or_(*[func.lower(self.model.name).contains(f'%{n}%') for n in name.lower().split(' ')]))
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
            .where(or_(*[
                func.lower(self.model.name).contains(f'%{term}%')
                for term in name.lower().split(' ')
            ]))
            .order_by(self.model.id)
        )
        if self.load:
            query = query.options(*self.load)
        return await self.paginate(query, page, per_page)

    async def get_for_user_paginated(
        self,
        user_id: int,
        page: int | None = None,
        per_page: int = 5,
        editors_only: bool = False,
    ):
        query = (
            select(self.model)
            .join(ReaderDB)
            .where(ReaderDB.user_id == user_id)
        )
        if editors_only:
            editor_rank = func.coalesce(
                self.model._setting['editor_rank'].as_integer(),
                EDITOR_RANK,
            )
            query = query.where(ReaderDB.rank <= editor_rank)
        query = query.order_by(self.model.id)
        if self.load:
            query = query.options(*self.load)
        return await self.paginate(query, page, per_page)

    async def get_for_subscribe_paginated(
        self,
        user_id: int,
        page: int | None = None,
        per_page: int = 5,
    ):
        subscribed = (
            select(ReaderDB.id)
            .where(
                ReaderDB.news_paper_id == self.model.id,
                ReaderDB.user_id == user_id,
                ReaderDB.user_id == user_id,
            )
            .exists()
        )
        query = select(self.model).where(~subscribed).order_by(self.model.id)
        if self.load:
            query = query.options(*self.load)
        return await self.paginate(query, page, per_page)
