from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ChessGameData(BaseModel):
    fen: str
    moves: list[str] = Field(default_factory=list)


class ChessBoardQuery(BaseModel):
    game: ChessGameData | None = None
    selected: str | None = Field(default=None, pattern=r'^[a-h][1-8]$')


class ChessSelectQuery(BaseModel):
    game: ChessGameData
    selected: str | None = Field(default=None, pattern=r'^[a-h][1-8]$')
    square: str = Field(pattern=r'^[a-h][1-8]$')


class ChessBoardState(BaseModel):
    game: ChessGameData
    squares: list[list[str | None]]
    white_turn: bool
    finished: bool
    is_check: bool = False
    is_checkmate: bool = False
    captured_by_white: list[str] = []
    captured_by_black: list[str] = []
    winner: bool | None = None
    selected: str | None = None
    movable_squares: list[str] = []
    legal_squares: list[str] = []
    attacked_squares: list[str] = []


ChessColor = Literal['white', 'black', 'random']
ChessAction = Literal['choose', 'resign', 'accept', 'decline', 'cancel']


class ChessParticipant(BaseModel):
    user_id: int
    name: str
    tg_id: int | None = None


class ChessStoredBoard(ChessBoardState):
    game_id: int
    opponent_user_id: int | None = None
    status: str
    result: str | None = None
    owner: ChessParticipant | None = None
    opponent: ChessParticipant | None = None
    owner_is_white: bool = True
    owner_color: ChessColor | None = None
    opponent_color: ChessColor | None = None
    invite_token: str | None = None
    pgn: str | None = None


class ChessPgn(BaseModel):
    pgn: str


class ChessMoves(BaseModel):
    game_id: int
    moves: list[str]


class ChessSquareQuery(BaseModel):
    square: str = Field(pattern=r'^[a-h][1-8]$')


class ChessStatistics(BaseModel):
    games_started: int = 0
    games_finished: int = 0
    active: int = 0
    checkmates: int = 0
    draws: int = 0
    resignations: int = 0
    moves: int = 0


class ChessPlayerCard(BaseModel):
    player: ChessParticipant
    statistics: ChessStatistics


class ChessHistoryGame(BaseModel):
    game_id: int
    started_at: datetime
    finished_at: datetime | None
    status: str
    result: str | None
    winner: bool | None
    game: ChessGameData
    current_fen: str
    half_moves: int
    captured_by_white: list[str]
    captured_by_black: list[str]
    owner_user_id: int | None = None
    opponent_user_id: int | None = None
    owner_is_white: bool = True


class ChessHistory(BaseModel):
    games: list[ChessHistoryGame]
    page: int
    per_page: int
    count: int


class ChessChallengeQuery(BaseModel):
    opponent_user_id: int | None = Field(default=None, gt=0)


class ChessJoinQuery(BaseModel):
    token: str = Field(pattern=r'^[A-Za-z0-9_-]{16}$')


class ChessColorQuery(BaseModel):
    color: ChessColor
