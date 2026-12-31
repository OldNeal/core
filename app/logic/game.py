from app.exception.base import PermissionException
from app.exception.game import (
    GameAccountNotFoundError,
    GameSessionConflictError,
    GameSessionNotFoundError,
    GameVersionConflictError,
)
from app.logic.base import BaseLogic
from app.validate.api.game import GameAccount, GameSession, GameSessionCreate, GameSessionUpdate


class GameLogic(BaseLogic):
    async def account(self, tg_id: int) -> GameAccount:
        user = await self.dao.user.query_by_tg_id(tg_id)
        if user is None:
            raise GameAccountNotFoundError()
        if user.is_ban:
            raise PermissionException()
        return GameAccount(id=user.id)

    async def active_sessions(self, after_id: int, per_page: int) -> list[GameSession]:
        rows = await self.dao.game.active_sessions(after_id, per_page)
        return [GameSession.model_validate(row) for row in rows]

    async def get_session(self, session_id: int) -> GameSession:
        row = await self.dao.game.find_one_or_none_by_id(session_id)
        if row is None:
            raise GameSessionNotFoundError()
        return GameSession.model_validate(row)

    async def _inherit_config(self, chat_id: int, game: str, state: dict) -> dict:
        previous = await self.dao.game.latest_config(chat_id, game)
        if not isinstance(previous, dict):
            return state
        config = state['config'] | previous
        state = {**state, 'config': config}
        seconds = config.get('lobby_seconds')
        if state.get('status') == 'lobby' and type(seconds) is int and 'phase_started' in state:
            state['deadline'] = state['phase_started'] + seconds
        return state

    async def create_session(self, query: GameSessionCreate) -> GameSession:
        state = query.state
        if query.game in ('mafia', 'bunker', 'spy', 'crocodile', 'whoami') and isinstance(state.get('config'), dict):
            state = await self._inherit_config(query.chat_id, query.game, state)
        row = await self.dao.game.create_session(
            query.chat_id, query.thread_id, query.game, state,
            active=state.get('status') not in ('finished', 'cancelled'),
        )
        if row is None:
            raise GameSessionConflictError()
        await self.dao.game.save_snapshot(row)
        return GameSession.model_validate(row)

    async def update_session(self, session_id: int, query: GameSessionUpdate) -> GameSession:
        row = await self.dao.game.update_session(
            session_id, query.version, query.state,
            active=query.state.get('status') not in ('finished', 'cancelled'),
        )
        if row is None:
            await self.get_session(session_id)
            raise GameVersionConflictError()
        await self.dao.game.save_snapshot(row)
        return GameSession.model_validate(row)
