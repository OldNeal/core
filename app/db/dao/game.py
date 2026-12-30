from sqlalchemy import select, text, update
from sqlalchemy.dialects.postgresql import insert

from app.db.dao.base import BaseDAO
from app.db.models.game import GameSessionDB, GameSnapshotDB


class GameDAO(BaseDAO[GameSessionDB]):
    model = GameSessionDB

    async def active_sessions(self) -> list[GameSessionDB]:
        query = select(self.model).where(self.model.active).order_by(self.model.id)
        return list(await self.session.scalars(query))

    async def create_session(
        self, chat_id: int, thread_id: int, game: str, state: dict, active: bool,
    ) -> GameSessionDB | None:
        if game == 'mafia' and isinstance(state.get('config'), dict):
            previous = await self.session.scalar(
                select(self.model.state['config'])
                .where(self.model.chat_id == chat_id, self.model.game == game,
                       self.model.active.is_(False), self.model.state['config'].is_not(None))
                .order_by(self.model.id.desc()).limit(1)
            )
            if isinstance(previous, dict):
                state = {**state, 'config': state['config'] | previous}
                seconds = state['config'].get('lobby_seconds')
                if state.get('status') == 'lobby' and type(seconds) is int and 'phase_started' in state:
                    state['deadline'] = state['phase_started'] + seconds
        query = (
            insert(self.model)
            .values(chat_id=chat_id, thread_id=thread_id, game=game, state=state, active=active, version=1)
            .on_conflict_do_nothing(index_elements=['chat_id', 'thread_id'], index_where=text('active'))
            .returning(self.model)
        )
        return await self.session.scalar(query)

    async def update_session(
        self, session_id: int, version: int, state: dict, active: bool,
    ) -> GameSessionDB | None:
        query = (
            update(self.model)
            .where(self.model.id == session_id, self.model.version == version, self.model.active)
            .values(state=state, active=active, version=self.model.version + 1)
            .returning(self.model)
        )
        return await self.session.scalar(query, execution_options={'populate_existing': True})

    async def save_snapshot(self, game: GameSessionDB) -> None:
        self.session.add(GameSnapshotDB(session_id=game.id, version=game.version, state=game.state))
        await self.session.flush()
