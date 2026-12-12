from app.db.dao.base import BaseDAO
from app.db.models.main import TgChatDB
from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert


class TgChatDAO(BaseDAO[TgChatDB]):
    model = TgChatDB

    async def query_by_tg_id(self, tg_id: int):
        return await self.find_one_or_none({'tg_id':tg_id})

    async def upsert_info(self, tg_id: int, type: str, fullname: str, username: str | None):
        values = {'type': type, 'fullname': fullname, 'username': username}
        statement = insert(self.model).values(tg_id=tg_id, **values).on_conflict_do_update(
            index_elements=['tg_id'],
            set_=values | {'updated_at': func.now()},
        )
        await self.session.execute(statement)
