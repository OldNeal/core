from app.db.dao.base import BaseDAO
from app.db.models.organ import MemberDB, OrganDB
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import select, update, func, or_
from sqlalchemy.orm import selectinload


class OrganDAO(BaseDAO[OrganDB]):
    model = OrganDB
    load = [selectinload(model.members)]

    async def claim_chronicle_restore(self, organ_id: int) -> bool:
        statement = (
            update(self.model)
            .where(self.model.id == organ_id, self.model.chronicle_restored.is_(False))
            .values(chronicle_restored=True)
            .returning(self.model.id)
        )
        return await self.session.scalar(statement) is not None

    async def lock_by_id(self, organ_id: int) -> bool:
        query = select(OrganDB.id).where(OrganDB.id == organ_id).with_for_update(key_share=True)
        return await self.session.scalar(query) is not None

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
        name: str | None,
        page: int | None = None,
        per_page: int = 5,
        *,
        applications_only: bool = False,
    ):
        query = select(self.model).order_by(self.model.id)
        if name is not None:
            query = query.where(or_(*[
                func.lower(self.model.name).contains(f'%{term}%')
                for term in name.lower().split(' ')
            ]))
        if applications_only:
            setting = self.model._setting
            query = query.where(
                setting['closen'].as_boolean().is_(True),
                setting['hidden'].as_boolean().is_not(True),
                setting['applications_enabled'].as_boolean().is_not(False),
            )
        if self.load:
            query = query.options(*self.load)
        return await self.paginate(query, page, per_page)

    async def top_by_members_paginated(
        self,
        page: int | None = None,
        per_page: int = 5,
    ):
        top_organs = (
            select(
                self.model.id.label('id'),
                func.count(MemberDB.user_id).label('member_count'),
            )
            .outerjoin(MemberDB)
            .group_by(self.model.id)
            .order_by(func.count(MemberDB.user_id).desc(), self.model.id)
            .limit(6)
            .subquery()
        )
        query = (
            select(self.model)
            .join(top_organs, self.model.id == top_organs.c.id)
            .order_by(top_organs.c.member_count.desc(), self.model.id)
        )
        if self.load:
            query = query.options(*self.load)
        return await self.paginate(query, page, per_page)

    async def top_by_created_at_paginated(
        self,
        page: int | None = None,
        per_page: int = 5,
    ):
        top_organs = (
            select(self.model.id.label('id'), self.model.created_at.label('created_at'))
            .order_by(self.model.created_at, self.model.id)
            .limit(6)
            .subquery()
        )
        query = (
            select(self.model)
            .join(top_organs, self.model.id == top_organs.c.id)
            .order_by(top_organs.c.created_at, self.model.id)
        )
        if self.load:
            query = query.options(*self.load)
        return await self.paginate(query, page, per_page)
