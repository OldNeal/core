from app.db.dao.base import BaseDAO
from app.db.models.main import ChatDB
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert


class ChatDAO(BaseDAO[ChatDB]):
    model = ChatDB

    async def list_telegram_ids(self):
        statement = select(self.model.id, self.model.tg_id).where(self.model.tg_id.is_not(None))
        return (await self.session.execute(statement)).tuples().all()

    async def query_by_tg_id(self, tg_id: int, *, lock: bool = False) -> ChatDB | None:
        statement = select(self.model).where(self.model.tg_id == tg_id)
        if lock:
            statement = statement.with_for_update(of=self.model)
        return await self.session.scalar(statement)

    async def get_or_create_by_tg_id(self, tg_id: int) -> tuple[ChatDB, bool]:
        statement = (
            insert(self.model).values(tg_id=tg_id)
            .on_conflict_do_nothing(index_elements=['tg_id'])
            .returning(self.model.id)
        )
        chat = await self.query_by_tg_id(tg_id, lock=True)
        if chat is not None:
            return chat, False
        while True:
            inserted_id = await self.session.scalar(statement)
            chat = await self.query_by_tg_id(tg_id, lock=True)
            if chat is not None:
                return chat, inserted_id is not None

    async def lock_by_id(self, chat_id: int) -> ChatDB | None:
        statement = select(self.model).where(self.model.id == chat_id).with_for_update(of=self.model)
        return await self.session.scalar(statement)
