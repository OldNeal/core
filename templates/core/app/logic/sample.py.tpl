from app.exception.base import PageDontFindError
from app.exception.sample import SampleNotFoundError
from app.logic.base import BaseLogic
from app.validate.api.sample import AnswerSamples, SampleInfo


class SampleLogic(BaseLogic):
    async def list_samples(self, page: int, per_page: int) -> AnswerSamples:
        rows, count = await self.dao.sample.find_all_paginated(
            page=page,
            per_page=per_page,
        )
        pagination = self.pagination(page, per_page, count)
        if page > 0 and page >= pagination.max:
            raise PageDontFindError(page=page)
        return AnswerSamples(
            samples=[SampleInfo.model_validate(row) for row in rows],
            page=pagination,
            count=count,
        )

    async def get_sample(self, sample_id: int) -> SampleInfo:
        row = await self.dao.sample.find_one_or_none_by_id(sample_id)
        if row is None:
            raise SampleNotFoundError()
        return SampleInfo.model_validate(row)
