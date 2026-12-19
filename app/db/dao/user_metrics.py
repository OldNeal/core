from datetime import date
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from app.db.dao.base import BaseDAO
from app.db.models.achievement import AchievementWalletDB, UserActivityDayDB, UserMetricsDB
from app.db.models.player import PlayerDB
from app.db.models.question import AnswerQuestionDB, EruditeDB, QuestionDB, ResultsQuestionDB


class UserMetricsDAO(BaseDAO[UserMetricsDB]):
    model = UserMetricsDB

    async def global_stats(self) -> dict[str, int]:
        metrics = self.model
        answers = metrics.answers_overall
        total = func.coalesce(answers['total'].as_integer(), 0)
        correct = func.coalesce(answers['correct'].as_integer(), 0)
        earned = select(func.coalesce(func.sum(AchievementWalletDB.total_earned), 0)).scalar_subquery()
        statement = select(
            func.coalesce(func.sum(metrics.messages), 0).label('messages'),
            func.coalesce(func.sum(metrics.message_points), 0).label('message_points'),
            func.coalesce(func.sum(metrics.answer_points), 0).label('answer_points'),
            func.coalesce(func.sum(metrics.question_author_points), 0).label('question_author_points'),
            func.coalesce(func.sum(metrics.questions_created), 0).label('questions_created'),
            func.coalesce(func.sum(total), 0).label('answers_total'),
            func.coalesce(func.sum(correct), 0).label('answers_correct'),
            func.coalesce(func.sum(total - correct), 0).label('answers_incorrect'),
            func.coalesce(func.max(answers['longest_streak'].as_integer()), 0).label('longest_answer_streak'),
            func.coalesce(func.max(metrics.longest_activity_streak), 0).label('longest_activity_streak'),
            earned.label('achievement_points_earned'),
        )
        result = dict((await self.session.execute(statement)).mappings().one())
        result['total_points'] = result['message_points'] + result['answer_points'] + result['question_author_points']
        return result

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
