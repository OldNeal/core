from app.logic.base import BaseLogic
from app.logic.chess import StoredChessLogic
from app.exception.base import UserDontFind
from app.validate.api.player import PlayerCard, PlayerGames
from app.validate.api.question import RatingInfo


class PlayerLogic(BaseLogic):
    async def card(self) -> PlayerCard:
        user = await self.dao.player.identity(self.user_id)
        if user is None:
            raise UserDontFind()
        player = await self.dao.player.for_user(user.id)
        erudite = player.erudite if player else None
        return PlayerCard(
            user_id=user.id, player_id=player.id if player else None,
            name=user.name or f'Игрок {user.id}', tg_id=user.tg_id,
            games=PlayerGames(
                chess=await StoredChessLogic(self.dao.session, user_id=user.id).statistics(),
                erudite=RatingInfo(value=erudite.rating, deviation=erudite.rating_deviation,
                                   volatility=erudite.rating_volatility) if erudite else None,
            ),
        )
