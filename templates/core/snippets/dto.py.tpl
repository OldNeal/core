from pydantic import Field

from app.validate.api.base import AnswerBody, BaseAPIValidate, QueryBody


class SampleCreate(BaseAPIValidate):
    name: str = Field(min_length=1, max_length=100)


class QuerySampleCreate(QueryBody):
    sample: SampleCreate


class AnswerSampleCreate(AnswerBody):
    sample_id: int
