from fastapi import APIRouter, Depends, Path, Query

from app.api.depends.session import get_session
from app.api.depends.user import UserId
from app.service.chess import ChessService, StoredChessService
from app.validate.api.chess import (
    ChessAction, ChessBoardQuery, ChessBoardState, ChessChallengeQuery, ChessColorQuery, ChessHistory,
    ChessJoinQuery, ChessMoves, ChessPgn, ChessPlayerCard, ChessSelectQuery, ChessSquareQuery, ChessStatistics, ChessStoredBoard,
)
from app.validate.api.exception import BaseExceptionResponse


chess_router = APIRouter(prefix='/chess', tags=['chess'], responses={400: {'model': BaseExceptionResponse}, 404: {'model': BaseExceptionResponse}})


@chess_router.post('/board', response_model=ChessBoardState, operation_id='chess_board')
async def chess_board(query: ChessBoardQuery) -> ChessBoardState:
    return ChessService().board(query.game.model_dump() if query.game else None, query.selected)


@chess_router.post('/select', response_model=ChessBoardState, operation_id='chess_select')
async def chess_select(query: ChessSelectQuery) -> ChessBoardState:
    return ChessService().select(query.game.model_dump(), query.selected, query.square)


@chess_router.post('/games', response_model=ChessStoredBoard, operation_id='chess_game_start')
async def chess_game_start(user_id: UserId, session=Depends(get_session())):
    return await StoredChessService(session, user_id).start()


@chess_router.post('/challenges', response_model=ChessStoredBoard, operation_id='chess_challenge_create')
async def chess_challenge_create(query: ChessChallengeQuery, user_id: UserId, session=Depends(get_session())):
    return await StoredChessService(session, user_id).start(query.opponent_user_id, challenge=True)


@chess_router.get('/statistics', response_model=ChessStatistics, operation_id='chess_statistics')
async def chess_statistics(user_id: UserId, session=Depends(get_session(commit=False))):
    return await StoredChessService(session, user_id).statistics()


@chess_router.get('/player', response_model=ChessPlayerCard, operation_id='chess_player_card')
async def chess_player_card(user_id: UserId, session=Depends(get_session(commit=False))):
    return await StoredChessService(session, user_id).player_card()


@chess_router.get('/games', response_model=ChessHistory, operation_id='chess_game_history')
async def chess_game_history(
    user_id: UserId, page: int = Query(0, ge=0), per_page: int = Query(10, ge=1, le=100),
    session=Depends(get_session(commit=False)),
):
    return await StoredChessService(session, user_id).history(page, per_page)


@chess_router.get('/games/{game_id}', response_model=ChessStoredBoard, operation_id='chess_game_board')
async def chess_game_board(game_id: int, user_id: UserId, session=Depends(get_session(commit=False))):
    return await StoredChessService(session, user_id).board(game_id)


@chess_router.get('/games/{game_id}/pgn', response_model=ChessPgn, operation_id='chess_game_pgn')
async def chess_game_pgn(game_id: int, user_id: UserId, session=Depends(get_session(commit=False))):
    return await StoredChessService(session, user_id).pgn(game_id)


@chess_router.get('/games/{game_id}/moves', response_model=ChessMoves, operation_id='chess_game_moves')
async def chess_game_moves(game_id: int, user_id: UserId, session=Depends(get_session(commit=False))):
    return await StoredChessService(session, user_id).moves(game_id)


@chess_router.get('/games/{game_id}/moves/{ply}', response_model=ChessBoardState, operation_id='chess_game_position')
async def chess_game_position(game_id: int, user_id: UserId, ply: int = Path(ge=0), session=Depends(get_session(commit=False))):
    return await StoredChessService(session, user_id).position(game_id, ply)


@chess_router.post('/games/{game_id}/select', response_model=ChessStoredBoard, operation_id='chess_game_select')
async def chess_game_select(game_id: int, query: ChessSquareQuery, user_id: UserId, session=Depends(get_session())):
    return await StoredChessService(session, user_id).select(game_id, query.square)


@chess_router.post('/games/{game_id}/join', response_model=ChessStoredBoard, operation_id='chess_game_join')
async def chess_game_join(game_id: int, query: ChessJoinQuery, user_id: UserId, session=Depends(get_session())):
    return await StoredChessService(session, user_id).join(game_id, query.token)


@chess_router.post('/games/{game_id}/color', response_model=ChessStoredBoard, operation_id='chess_game_color')
async def chess_game_color(game_id: int, query: ChessColorQuery, user_id: UserId, session=Depends(get_session())):
    return await StoredChessService(session, user_id).choose_color(game_id, query.color)


@chess_router.post('/games/{game_id}/{action}', response_model=ChessStoredBoard, operation_id='chess_game_action')
async def chess_game_action(game_id: int, action: ChessAction, user_id: UserId, session=Depends(get_session())):
    return await StoredChessService(session, user_id).action(game_id, action)
