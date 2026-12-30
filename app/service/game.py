from sqlalchemy.ext.asyncio import AsyncSession

from app.logic.game import GameLogic
from app.redis.store import store
from app.service.base import BaseService
from app.validate.api.game import (
    GameAccount,
    GameHeartbeat,
    GameHeartbeatResult,
    GameSession,
    GameSessionCreate,
    GameSessionUpdate,
)


class GameService(BaseService):
    def __init__(self, session: AsyncSession):
        super().__init__(session)
        self.logic = GameLogic(session)

    async def account(self, tg_id: int) -> GameAccount:
        return await self.logic.account(tg_id)

    async def active_sessions(self, after_id: int, per_page: int) -> list[GameSession]:
        return await self.logic.active_sessions(after_id, per_page)

    async def get_session(self, session_id: int) -> GameSession:
        return await self.logic.get_session(session_id)

    async def create_session(self, query: GameSessionCreate) -> GameSession:
        return await self.logic.create_session(query)

    async def update_session(self, session_id: int, query: GameSessionUpdate) -> GameSession:
        return await self.logic.update_session(session_id, query)

    @staticmethod
    async def heartbeat(query: GameHeartbeat) -> GameHeartbeatResult:
        return GameHeartbeatResult(previous=await store.game.heartbeat())
