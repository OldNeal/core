from sqlalchemy.ext.asyncio import AsyncSession

from app.logic.achievement import AchievementLogic
from app.service.base import BaseService
from app.validate.api.achievement import (
    AchievementBalance,
    AchievementCatalogEntry,
    AchievementProgress,
    AchievementSeriesPage,
    AchievementShowcase,
    AchievementStatistics,
    AnswerMetricsRestore,
)


class AchievementService(BaseService):
    def __init__(
        self,
        session: AsyncSession,
        user_id: int | None = None,
        purpose_user_id: int | None = None,
        is_admin: bool = False,
    ):
        super().__init__(session, user_id, purpose_user_id, is_admin)
        self.logic = AchievementLogic(
            session, user_id=user_id, purpose_user_id=purpose_user_id, is_admin=self.is_admin,
        )

    async def catalog(self) -> list[AchievementCatalogEntry]:
        return await self.logic.catalog()

    async def collection(self, user_id: int) -> list[AchievementProgress]:
        return await self.logic.collection(user_id)

    async def collection_page(self, user_id: int, page: int, per_page: int, show_all: bool, sort_progress: bool) -> AchievementSeriesPage:
        return await self.logic.collection_page(user_id, page, per_page, show_all, sort_progress)

    async def achievement(self, user_id: int, code: str) -> list[AchievementProgress]:
        return await self.logic.achievement(user_id, code)

    async def balance(self, user_id: int) -> AchievementBalance:
        return await self.logic.balance(user_id)

    async def statistics(self, user_id: int) -> AchievementStatistics:
        return await self.logic.statistics(user_id)

    async def set_showcase(self, user_id: int, showcase: AchievementShowcase) -> AchievementShowcase:
        return await self.logic.set_showcase(user_id, showcase)

    async def restore_metrics(self, user_id: int) -> AnswerMetricsRestore:
        return await self.logic.restore_metrics(user_id)

    async def backfill_user(self, user_id: int) -> None:
        await self.logic.backfill_user(user_id)
