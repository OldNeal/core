from app.logic.stats import StatsLogic
from app.service.base import BaseService
from app.validate.api.stats import LeaderboardKind

class StatsService(BaseService):
    def __init__(self, session, user_id: int | None = None, purpose_user_id: int | None = None, is_admin: bool = False):
        super().__init__(session, user_id, purpose_user_id, is_admin)
        self.logic = StatsLogic(session, user_id=user_id, purpose_user_id=purpose_user_id, is_admin=self.is_admin)

    async def all(self):
        return await self.logic.all()

    async def global_metrics(self):
        return await self.logic.global_metrics()

    async def leaderboard(self, kind: LeaderboardKind):
        return await self.logic.leaderboard(kind)

    async def sequence_beyonders(self, sequence: int, page: int, per_page: int):
        return await self.logic.sequence_beyonders(sequence, page, per_page)
