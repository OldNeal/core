from pydantic import Field, field_validator
from typing import Literal
from app.validate.api.base import AnswerBaseBody, AnswerBody, BaseAPIValidate, Page

class QustionBase(BaseAPIValidate):
    body: str
    description: str | None = None
    tags: list[str] = Field(default_factory=list)

    @field_validator('tags', mode='before')
    @classmethod
    def empty_tags(cls, value):
        return [] if value is None else value

class QuestionCreate(QustionBase):
    correct_answers: list[str]
    incorrect_answers: list[str]

class QueryQuestionCreate(BaseAPIValidate):
    purpose_user_id: int | None = None
    question: QuestionCreate

class QuestionAnswerUpdate(BaseAPIValidate):
    answer_id: int | None = None
    body: str
    is_correct: bool

class QuestionUpdate(BaseAPIValidate):
    question_id: int
    name: str | None = None
    description: str | None = None
    tags: list[str] | None = None
    is_hidden: bool | None = None
    answers: list[QuestionAnswerUpdate] | None = None

class QueryQuestionUpdate(BaseAPIValidate):
    question: QuestionUpdate

class QuestionAnswer(BaseAPIValidate):
    answer_id: int
    body: str
    is_correct: bool | None = None

class RatingInfo(BaseAPIValidate):
    value: float
    deviation: float
    volatility: float

class Question(QustionBase):
    question_id: int
    is_hidden: bool
    answers: list[QuestionAnswer]
    rating: RatingInfo | None = None

class QuestionSummary(QustionBase):
    question_id: int
    is_hidden: bool
    total_answers: int
    rating: RatingInfo | None = None

class AnswerQuestionAnswer(AnswerBody):
    answer_id: int
    is_correct: bool
    question: Question
    activity_points: int = 0
    player_rating: RatingInfo | None = None

class AnswerQuestion(AnswerBody):
    question: Question
    activity_points: int = 0

class AnswerAllQuestions(AnswerBaseBody):
    questions: list[QuestionSummary]
    page: Page | None = None
    count: int = 0

class AnswerMyQuestions(AnswerBaseBody):
    questions: list[Question]
    page: Page | None = None
    count: int = 0

class AnswerRandomQuestion(AnswerBaseBody):
    question: Question

class AnswerQuestionSearch(AnswerAllQuestions):
    search_value: str

class SimilarQuestion(BaseAPIValidate):
    question_id: int
    body: str
    is_hidden: bool = False
    similarity: float = Field(ge=0, le=1)
    method: Literal['ai', 'math']

class AnswerSimilarQuestions(AnswerBaseBody):
    search_value: str
    questions: list[SimilarQuestion]
    ai_used: bool = False

class AnswerQuestionAuthor(AnswerBaseBody):
    author_user_id: int
    author_tg_id: int | None = None

class AnswerQuestionAuthorCount(AnswerBaseBody):
    author_user_id: int
    count: int

class QuestionAnswerStatistics(QuestionAnswer):
    count: int

class AnswerQuestionStatistics(AnswerBody):
    question_id: int
    is_hidden: bool
    tags: list[str] = Field(default_factory=list)
    answers: list[QuestionAnswerStatistics]
    statistics: 'UserQuestionStatistics'

class UserQuestionStatistics(BaseAPIValidate):
    total: int
    correct: int
    incorrect: int
    accuracy: float

class AnswerUserQuestionStatistics(AnswerBody):
    statistics: UserQuestionStatistics
    rating: RatingInfo | None = None

class AnswerQuestionLimit(AnswerBaseBody):
    used: int = 0
    limit: int = 0
    remaining: int = 0
    ttl: int = 0
    correct_answer_reward: int = 0
