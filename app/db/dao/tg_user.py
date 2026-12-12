from app.db.dao.base import BaseDAO
from app.db.models.main import TgUserDB
from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert


class TgUserDAO(BaseDAO[TgUserDB]):
    model = TgUserDB

    async def query_by_tg_id(self, tg_id: int):
        return await self.find_one_or_none({'tg_id':tg_id})

    async def upsert(self, tg_id: int, fullname: str | None, username: str | None) -> TgUserDB:
        values = {'fullname': fullname, 'username': username}
        statement = insert(self.model).values(tg_id=tg_id, **values).on_conflict_do_update(
            index_elements=['tg_id'],
            set_=values | {'updated_at': func.now()},
        ).returning(self.model)
        return (await self.session.execute(statement, execution_options={'populate_existing': True})).scalar_one()
