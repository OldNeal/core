from app.db.dao.base import BaseDAO
from app.db.models.player import PlayerDB
from app.db.models.question import EruditeDB, AnswerQuestionDB, ResultsQuestionDB
from sqlalchemy import select, func


class ResultsQuestionDAO(BaseDAO[ResultsQuestionDB]):
    model = ResultsQuestionDB

    async def last_answered_at(self, erudite_id: int, answer_id: int):
        query = (
            select(func.max(self.model.created_at))
            .where(
                self.model.erudite_id == erudite_id,
                self.model.answer_id == answer_id,
            )
        )
        return await self.session.scalar(query)

    async def statistics_by_user(self, user_id: int):
        query = (
            select(AnswerQuestionDB.is_correct, func.count(self.model.id))
            .join(EruditeDB, self.model.erudite_id == EruditeDB.id)
            .join(PlayerDB, EruditeDB.player_id == PlayerDB.id)
            .join(AnswerQuestionDB, self.model.answer_id == AnswerQuestionDB.id)
            .where(PlayerDB.user_id == user_id)
            .group_by(AnswerQuestionDB.is_correct)
        )
        result = await self.session.execute(query)
        return dict(result.all())
