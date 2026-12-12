from datetime import date
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from app.db.dao.base import BaseDAO
from app.db.models.achievement import UserActivityDayDB, UserMetricsDB
from app.db.models.player import PlayerDB
from app.db.models.question import AnswerQuestionDB, EruditeDB, QuestionDB, ResultsQuestionDB


class UserMetricsDAO(BaseDAO[UserMetricsDB]):
    model = UserMetricsDB

    async def metrics(self, user_id: int) -> UserMetricsDB | None:
        return await self.session.scalar(select(UserMetricsDB).where(UserMetricsDB.user_id == user_id))

    async def get_or_create(self, user_id: int) -> UserMetricsDB:
        # Writers hold the corresponding UserDB row lock until commit.
        metrics = await self.metrics(user_id)
        if metrics is None:
            metrics = UserMetricsDB(user_id=user_id)
            self.session.add(metrics)
            await self.session.flush()
        return metrics

    async def add_activity_days(self, user_id: int, days: set[date]):
        if days:
            statement = insert(UserActivityDayDB).values([
                {'user_id': user_id, 'day': day} for day in sorted(days)
            ]).on_conflict_do_nothing(index_elements=['user_id', 'day'])
            await self.session.execute(statement)

    async def activity_days(self, user_id: int) -> list[date]:
        statement = (
            select(UserActivityDayDB.day)
            .where(UserActivityDayDB.user_id == user_id)
            .order_by(UserActivityDayDB.day)
        )
        return list(await self.session.scalars(statement))

    async def historical_answers(self, user_id: int):
        statement = (
            select(QuestionDB.difficulty, AnswerQuestionDB.is_correct)
            .select_from(ResultsQuestionDB)
            .join(EruditeDB, EruditeDB.id == ResultsQuestionDB.erudite_id)
            .join(PlayerDB, PlayerDB.id == EruditeDB.player_id)
            .join(AnswerQuestionDB, AnswerQuestionDB.id == ResultsQuestionDB.answer_id)
            .join(QuestionDB, QuestionDB.id == AnswerQuestionDB.question_id)
            .where(PlayerDB.user_id == user_id, ResultsQuestionDB.achievement_difficulty.is_(None))
            .order_by(ResultsQuestionDB.created_at, ResultsQuestionDB.id)
        )
        return (await self.session.execute(statement)).tuples().all()

    async def historical_questions_created(self, user_id: int) -> int:
        statement = (
            select(func.count(QuestionDB.id))
            .join(EruditeDB, EruditeDB.id == QuestionDB.author_id)
            .join(PlayerDB, PlayerDB.id == EruditeDB.player_id)
            .where(PlayerDB.user_id == user_id, QuestionDB.achievement_tracked.is_(False))
        )
        return await self.session.scalar(statement)

    async def authored_question_ids(self, user_id: int) -> set[int]:
        statement = (
            select(QuestionDB.id)
            .join(EruditeDB, EruditeDB.id == QuestionDB.author_id)
            .join(PlayerDB, PlayerDB.id == EruditeDB.player_id)
            .where(PlayerDB.user_id == user_id)
        )
        return set(await self.session.scalars(statement))
