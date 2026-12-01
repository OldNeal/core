from pydantic import Field

from app.validate.api.base import AnswerBody, BaseAPIValidate


class SampleCreate(BaseAPIValidate):
    name: str = Field(min_length=1, max_length=100)


class QuerySampleCreate(BaseAPIValidate):
    sample: SampleCreate


class AnswerSampleCreate(AnswerBody):
    sample_id: int
