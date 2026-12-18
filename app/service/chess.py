from sqlalchemy.ext.asyncio import AsyncSession

from app.exception.chess import ChessDataError
from app.logic.chess import ChessLogic, StoredChessLogic
from app.service.base import BaseService
from app.validate.api.chess import (
    ChessAction,
    ChessBoardState,
    ChessColor,
    ChessHistory,
    ChessMoves,
    ChessPgn,
    ChessPlayerCard,
    ChessStatistics,
    ChessStoredBoard,
)


class ChessService:
    def __init__(self):
        self.logic = ChessLogic()

    def board(self, game: dict | None = None, selected: str | None = None) -> ChessBoardState:
        try:
            return self.logic.chess_board(game, selected)
        except (ValueError, KeyError, TypeError) as error:
            raise ChessDataError() from error

    def select(self, game: dict, selected: str | None, square: str) -> ChessBoardState:
        try:
            return self.logic.chess_select(game, selected, square)
        except (ValueError, KeyError, TypeError) as error:
            raise ChessDataError() from error


class StoredChessService(BaseService):
    def __init__(self, session: AsyncSession, user_id: int):
        super().__init__(session, user_id)
        self.logic = StoredChessLogic(session, user_id=user_id)

    async def start(self, opponent_user_id: int | None = None, *, challenge: bool = False) -> ChessStoredBoard:
        return await self.logic.start(opponent_user_id, challenge=challenge)

    async def board(self, game_id: int) -> ChessStoredBoard:
        return await self.logic.board(game_id)

    async def moves(self, game_id: int) -> ChessMoves:
        return await self.logic.moves(game_id)

    async def position(self, game_id: int, ply: int) -> ChessBoardState:
        return await self.logic.position(game_id, ply)

    async def pgn(self, game_id: int) -> ChessPgn:
        return await self.logic.pgn(game_id)

    async def join(self, game_id: int, token: str) -> ChessStoredBoard:
        return await self.logic.join(game_id, token)

    async def choose_color(self, game_id: int, color: ChessColor) -> ChessStoredBoard:
        return await self.logic.choose_color(game_id, color)

    async def select(self, game_id: int, square: str) -> ChessStoredBoard:
        return await self.logic.select(game_id, square)

    async def action(self, game_id: int, action: ChessAction) -> ChessStoredBoard:
        return await self.logic.action(game_id, action)

    async def statistics(self) -> ChessStatistics:
        return await self.logic.statistics()

    async def player_card(self) -> ChessPlayerCard:
        return await self.logic.player_card()

    async def history(self, page: int, per_page: int) -> ChessHistory:
        return await self.logic.history(page, per_page)
