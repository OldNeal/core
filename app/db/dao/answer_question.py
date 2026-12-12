from app.db.dao.base import BaseDAO
from app.db.models.question import AnswerQuestionDB


class AnswerQuestionDAO(BaseDAO[AnswerQuestionDB]):
    model = AnswerQuestionDB
