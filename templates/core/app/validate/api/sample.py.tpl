from app.validate.api.base import AnswerBaseBody, BaseAPIValidate, Page


class SampleInfo(BaseAPIValidate):
    id: int
    name: str


class AnswerSamples(AnswerBaseBody):
    samples: list[SampleInfo]
    page: Page
    count: int
