from datetime import datetime

from sqlalchemy import and_, func, or_, select

from app.db.dao.base import BaseDAO
from app.db.models.buff import BuffActionDB, BuffGrantDB


class BuffDAO(BaseDAO[BuffGrantDB]):
    model = BuffGrantDB

    async def lock(self, key: str):
        await self.session.execute(select(func.pg_advisory_xact_lock(func.hashtext(key))))

    async def action(self, user_id: int, action_id: str):
        return await self.session.scalar(select(BuffActionDB).where(
            BuffActionDB.user_id == user_id, BuffActionDB.action_id == action_id,
        ))

    async def source_grants(self, data):
        statement = select(self.model).where(
            self.model.definition == data.definition, self.model.scope == data.scope,
            self.model.target_id == data.target_id, self.model.source == data.source,
        ).order_by(self.model.id).with_for_update()
        return (await self.session.scalars(statement)).all()

    @staticmethod
    def active(at: datetime):
        return and_(
            BuffGrantDB.revoked_at.is_(None),
            or_(BuffGrantDB.expires_at.is_(None), BuffGrantDB.expires_at > at),
            or_(BuffGrantDB.remaining_uses.is_(None), BuffGrantDB.remaining_uses > 0),
        )

    async def relevant(self, player, definitions, at: datetime, history: bool):
        clauses = [self.model.scope == 'global']
        for scope, field in (
            ('personal', 'user_id'), ('organization', 'organ_id'), ('chat', 'chat_id'), ('server', 'server_id'),
        ):
            if player[field] is not None:
                clauses.append(and_(self.model.scope == scope, self.model.target_id == player[field]))
        active = self.active(at)
        statement = select(self.model).where(
            or_(*clauses), self.model.definition.in_(definitions), ~active if history else active,
        ).order_by(self.model.id)
        return (await self.session.scalars(statement)).all()

    async def lock_grants(self, ids: list[int]):
        statement = (
            select(self.model).where(self.model.id.in_(ids)).order_by(self.model.id)
            .with_for_update().execution_options(populate_existing=True)
        )
        return (await self.session.scalars(statement)).all()

    async def personal_grants(self, user_id: int, at: datetime):
        statement = select(self.model).where(
            self.model.scope == 'personal', self.model.target_id == user_id, self.active(at),
        ).order_by(self.model.id).with_for_update()
        return (await self.session.scalars(statement)).all()

    async def active_system_levels(self, key: str, source: str):
        statement = select(self.model.target_id, self.model.magnitude).where(
            self.model.definition == key, self.model.scope == 'personal',
            self.model.source == source, self.model.revoked_at.is_(None),
        )
        return dict((await self.session.execute(statement)).all())

    async def grants(self, page: int, per_page: int):
        return await self.paginate(select(self.model).order_by(self.model.id.desc()), page, per_page)
