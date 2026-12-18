from app.validate.api.base import AnswerBaseBody, BaseAPIValidate
from app.validate.api.chess import ChessStatistics
from app.validate.api.question import RatingInfo


class PlayerGames(BaseAPIValidate):
    chess: ChessStatistics
    erudite: RatingInfo | None = None


class PlayerCard(AnswerBaseBody):
    user_id: int
    player_id: int | None = None
    name: str
    tg_id: int | None = None
    games: PlayerGames
