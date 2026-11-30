from sqlalchemy.ext.asyncio import AsyncSession

from app.logic.sample import SampleLogic
from app.service.base import BaseService
from app.validate.api.sample import AnswerSamples, SampleInfo


class SampleService(BaseService):
    def __init__(
        self,
        session: AsyncSession,
        user_id: int | None = None,
        purpose_user_id: int | None = None,
        is_admin: bool = False,
    ):
        super().__init__(session, user_id, purpose_user_id, is_admin)
        self.logic = SampleLogic(
            session,
            user_id=user_id,
            purpose_user_id=purpose_user_id,
            is_admin=self.is_admin,
        )

    async def list_samples(self, page: int, per_page: int) -> AnswerSamples:
        return await self.logic.list_samples(page, per_page)

    async def get_sample(self, sample_id: int) -> SampleInfo:
        return await self.logic.get_sample(sample_id)
