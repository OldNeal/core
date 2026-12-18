from sqlalchemy import select
from sqlalchemy.orm import joinedload, lazyload, load_only

from app.db.dao.base import BaseDAO
from app.db.models.player import PlayerDB
from app.db.models.main import DsUserDB, TgUserDB, UserDB


class PlayerDAO(BaseDAO[PlayerDB]):
    model = PlayerDB

    async def identity(self, user_id: int):
        query = (select(UserDB).options(
            lazyload('*'),
            load_only(UserDB.id, UserDB._name, UserDB.tg_id, UserDB._setting),
            joinedload(UserDB.tg_user).load_only(TgUserDB.tg_id, TgUserDB.fullname),
            joinedload(UserDB.ds_user).load_only(DsUserDB.id, DsUserDB.username, DsUserDB.global_name),
        ).where(UserDB.id == user_id))
        return await self.session.scalar(query)

    async def for_user(self, user_id: int) -> PlayerDB | None:
        query = select(self.model).where(self.model.user_id == user_id).order_by(self.model.id).limit(1)
        return await self.session.scalar(query)
