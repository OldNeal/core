from sqlalchemy import or_, select

from app.db.dao.base import BaseDAO
from app.db.models.chess import ChessGameDB, ChessPlayerDB
from app.db.models.main import TgUserDB, UserDB
from app.db.models.player import PlayerDB


class ChessPlayerDAO(BaseDAO[ChessPlayerDB]):
    model = ChessPlayerDB


class ChessGameDAO(BaseDAO[ChessGameDB]):
    model = ChessGameDB

    def _for_user(self, user_id: int):
        return (
            select(self.model)
            .join(ChessPlayerDB)
            .join(PlayerDB)
            .where(or_(PlayerDB.user_id == user_id, self.model.opponent_user_id == user_id))
        )

    async def for_user(self, user_id: int) -> list[ChessGameDB]:
        return list(await self.session.scalars(self._for_user(user_id)))

    async def owned(self, game_id: int, user_id: int, *, lock: bool = False):
        query = self._for_user(user_id).where(self.model.id == game_id)
        if lock:
            query = query.with_for_update(of=self.model)
        return (await self.session.execute(query)).scalar_one_or_none()

    async def history(self, user_id: int, page: int, per_page: int):
        query = self._for_user(user_id).order_by(self.model.created_at.desc(), self.model.id.desc())
        return await self.paginate(query, page, per_page)

    async def owner_id(self, game_id: int):
        query = (select(PlayerDB.user_id).select_from(ChessGameDB).join(ChessPlayerDB).join(PlayerDB)
                 .where(ChessGameDB.id == game_id))
        return await self.session.scalar(query)

    async def owner_ids(self, game_ids: list[int]) -> dict[int, int]:
        if not game_ids:
            return {}
        query = (select(ChessGameDB.id, PlayerDB.user_id).select_from(ChessGameDB)
                 .join(ChessPlayerDB).join(PlayerDB).where(ChessGameDB.id.in_(game_ids)))
        return dict((await self.session.execute(query)).all())

    async def lock_game(self, game_id: int):
        query = select(ChessGameDB).where(ChessGameDB.id == game_id).with_for_update()
        return await self.session.scalar(query)

    async def participants(self, *user_ids: int | None):
        query = (select(UserDB.id, UserDB._name, UserDB.tg_id, TgUserDB.fullname)
                 .outerjoin(TgUserDB, TgUserDB.tg_id == UserDB.tg_id)
                 .where(UserDB.id.in_(user_ids)))
        return (await self.session.execute(query)).all()
