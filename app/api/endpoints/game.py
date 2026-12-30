from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.depends.session import get_session
from app.exception import get_exception_codes
from app.service.game import GameService
from app.validate.api.game import (
    GameAccount,
    GameHeartbeat,
    GameHeartbeatResult,
    GameSession,
    GameSessionCreate,
    GameSessionUpdate,
)


game_router = APIRouter(prefix='/games', tags=['games'])
ReadSession = Annotated[AsyncSession, Depends(get_session(commit=False))]
WriteSession = Annotated[AsyncSession, Depends(get_session(), scope='function')]
SessionId = Annotated[int, Path(gt=0, le=2**31 - 1)]
GAME_ERRORS = get_exception_codes(types=['game'])


@game_router.get('/account/{tg_id}', responses={403: GAME_ERRORS[403], 404: GAME_ERRORS[404]})
async def game_account(tg_id: Annotated[int, Path(gt=0, le=2**63 - 1)], session: ReadSession) -> GameAccount:
    return await GameService(session).account(tg_id)


@game_router.post('/heartbeat')
async def game_heartbeat(query: GameHeartbeat) -> GameHeartbeatResult:
    return await GameService.heartbeat(query)


@game_router.get('/sessions', response_model=list[GameSession])
async def game_sessions(
    session: ReadSession,
    after_id: Annotated[int, Query(ge=0, le=2**31 - 1)] = 0,
    per_page: Annotated[int, Query(ge=1, le=100)] = 100,
) -> list[GameSession]:
    return await GameService(session).active_sessions(after_id, per_page)


@game_router.post('/sessions', responses={409: GAME_ERRORS[409]})
async def game_session_create(query: GameSessionCreate, session: WriteSession) -> GameSession:
    return await GameService(session).create_session(query)


@game_router.get('/sessions/{session_id}', responses={404: GAME_ERRORS[404]})
async def game_session(session_id: SessionId, session: ReadSession) -> GameSession:
    return await GameService(session).get_session(session_id)


@game_router.put('/sessions/{session_id}', responses={404: GAME_ERRORS[404], 409: GAME_ERRORS[409]})
async def game_session_update(
    session_id: SessionId, query: GameSessionUpdate, session: WriteSession,
) -> GameSession:
    return await GameService(session).update_session(session_id, query)
