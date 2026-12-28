from math import ceil

from fastapi import HTTPException
from app.exception.base import PermissionException
from app.logic.buff import BuffEngine, status
from app.logic.buff_catalog import CATALOG
from app.service.base import BaseService
from app.validate.api.buff import BuffGrantInfo, BuffGrantInput, BuffGrantPage


class BuffService(BaseService):
    def __init__(self, session, user_id: int, is_admin: bool = False):
        super().__init__(session, user_id=user_id, is_admin=is_admin)
        self.logic = BuffEngine(session)

    def require_admin(self):
        if not self.is_admin:
            raise PermissionException()

    async def list_user(self, chat_id, server_id, history, page, per_page):
        return await self.logic.list_user(self.user_id, chat_id, server_id, history, page, per_page)

    async def list_organ(self, history, page, per_page):
        return await self.logic.list_organ(self.user_id, history, page, per_page)

    async def get_user_buff(self, definition, chat_id, server_id, history):
        result = await self.logic.list_user(self.user_id, chat_id, server_id, history, 0, 1, definition)
        if not result['items']:
            raise HTTPException(404, 'Эффект не найден')
        return result['items'][0]

    @staticmethod
    def grant_info(row):
        return BuffGrantInfo.model_validate({**row.model_dump(), 'revoked_at': row.revoked_at, 'status': status(row)})

    async def grant(self, data: BuffGrantInput):
        self.require_admin()
        if data.source.startswith('item-mode:'):
            raise HTTPException(422, 'Источник зарезервирован для режимов предметов')
        return self.grant_info(await self.logic.grant(data, actor_id=self.user_id))

    async def revoke(self, grant_id: int):
        self.require_admin()
        return self.grant_info(await self.logic.revoke(grant_id))

    async def grants(self, page: int, per_page: int):
        self.require_admin()
        rows, count = await self.logic.dao.grants(page, per_page)
        return BuffGrantPage(page=page, pages=ceil(count / per_page), items=[self.grant_info(row) for row in rows])

    def catalog(self):
        self.require_admin()
        return [
            {'definition': definition.key, 'name': definition.name, 'kind': definition.kind,
             'description': definition.description, 'condition': definition.condition,
             'default_bonus': definition.bonus.format(value=definition.default_magnitude),
             'scopes': definition.scopes}
            for definition in CATALOG.values()
            if definition.system_source is None
        ]
