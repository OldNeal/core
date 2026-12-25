from app.logic.activity import ActivityLogic
from app.service.base import BaseService
from app.validate.api.base import AnswerActivityPoints


class ActivityService(BaseService):
    def __init__(
        self,
        session,
        user_id: int | None = None,
        purpose_user_id: int | None = None,
        is_admin: bool = False,
    ):
        super().__init__(session, user_id, purpose_user_id, is_admin)
        self.logic = ActivityLogic(
            session,
            user_id=user_id,
            purpose_user_id=purpose_user_id,
            is_admin=self.is_admin,
        )

    async def get_activity_points_message(self, count: int = 1, reward_id: str | None = None):
        return await self.logic.get_activity_points_message(count, reward_id)

    async def get_activity_points_voice(self, minutes: int, reward_id: str | None = None) -> AnswerActivityPoints:
        return await self.logic.get_activity_points_voice(minutes, reward_id)

    async def get_activity_points_count(self):
        return await self.logic.get_activity_points_count()

    async def get_activity_points_limit(self):
        return await self.logic.get_activity_points_limit()

    async def reset_activity_points_limit(self, purpose_user_id: int):
        return await self.logic.reset_activity_points_limit(purpose_user_id)

    async def reset_all_activity_points_limits(self):
        return await self.logic.reset_all_activity_points_limits()
