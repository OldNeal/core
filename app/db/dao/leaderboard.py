from datetime import date, datetime, timedelta

from sqlalchemy import Integer, Numeric, Select, case, cast, func, literal, select, union_all
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased, joinedload, lazyload, load_only

from app.db.models.achievement import AchievementWalletDB, UserActivityDayDB, UserMetricsDB
from app.db.models.main import DsUserDB, TgUserDB, UserDB
from app.db.models.organ import MemberDB, OrganDB
from app.db.models.player import PlayerDB
from app.db.models.question import AnswerQuestionDB, EruditeDB, QuestionDB, ResultsQuestionDB


LEADERBOARD_SIZE = 10


class LeaderboardDAO:
    def __init__(self, session: AsyncSession):
        self.session = session

    @staticmethod
    def viewer_organ(user_id: int):
        return (
            select(MemberDB.organ_id)
            .where(MemberDB.user_id == user_id)
            .order_by(MemberDB.id)
            .limit(1)
            .scalar_subquery()
        )

    @staticmethod
    def organ_activity(start: date, today: date):
        active = (
            select(UserActivityDayDB.user_id)
            .where(UserActivityDayDB.day.between(start, today))
            .group_by(UserActivityDayDB.user_id)
            .having(func.count() >= 3)
            .subquery()
        )
        total = func.count(func.distinct(MemberDB.user_id))
        count = func.count(func.distinct(active.c.user_id))
        return (
            select(MemberDB.organ_id.label('entity_id'), (100 * cast(count, Numeric) / total).label('score'),
                   count.label('count'), total.label('total'))
            .outerjoin(active, active.c.user_id == MemberDB.user_id)
            .group_by(MemberDB.organ_id)
            .having(total >= 5)
        )

    @staticmethod
    def organ_members():
        return (
            select(MemberDB.organ_id.label('entity_id'),
                   func.count(func.distinct(MemberDB.user_id)).label('score'),
                   literal(None).label('count'), literal(None).label('total'))
            .group_by(MemberDB.organ_id)
        )

    @staticmethod
    def activity_streaks(today: date):
        day = UserActivityDayDB.day
        user = UserActivityDayDB.user_id
        # Consecutive dates share the same date minus their ordinal in the user's history.
        ordinal = func.row_number().over(partition_by=user, order_by=day)
        days = select(user, day, (day - cast(ordinal, Integer)).label('series')).where(day <= today).subquery()
        series = (
            select(days.c.user_id, func.count().label('length'), func.max(days.c.day).label('last_day'))
            .group_by(days.c.user_id, days.c.series)
            .subquery()
        )
        current = func.max(series.c.length).filter(series.c.last_day >= today - timedelta(days=1))
        return (
            select(series.c.user_id.label('entity_id'), current.label('score'),
                   func.max(series.c.length).label('count'), literal(None).label('total'))
            .group_by(series.c.user_id)
            .having(current.is_not(None))
        )

    @staticmethod
    def question_authors(start: datetime, end: datetime):
        responder = aliased(PlayerDB)
        responder_erudite = aliased(EruditeDB)
        return (
            select(PlayerDB.user_id.label('entity_id'), func.count(func.distinct(responder.user_id)).label('score'),
                   literal(None).label('count'), literal(None).label('total'))
            .select_from(ResultsQuestionDB)
            .join(AnswerQuestionDB, AnswerQuestionDB.id == ResultsQuestionDB.answer_id)
            .join(QuestionDB, QuestionDB.id == AnswerQuestionDB.question_id)
            .join(EruditeDB, EruditeDB.id == QuestionDB.author_id)
            .join(PlayerDB, PlayerDB.id == EruditeDB.player_id)
            .join(responder_erudite, responder_erudite.id == ResultsQuestionDB.erudite_id)
            .join(responder, responder.id == responder_erudite.player_id)
            .where(ResultsQuestionDB.created_at >= start, ResultsQuestionDB.created_at < end,
                   QuestionDB.is_hidden.is_(False), QuestionDB.is_deleted.is_(False),
                   responder.user_id != PlayerDB.user_id)
            .group_by(PlayerDB.user_id)
        )

    @staticmethod
    def hardest_questions():
        question = AnswerQuestionDB.question_id
        first_answers = (
            select(question, AnswerQuestionDB.is_correct, func.row_number().over(
                partition_by=(question, PlayerDB.user_id),
                order_by=(ResultsQuestionDB.created_at, ResultsQuestionDB.id),
            ).label('attempt'))
            .select_from(ResultsQuestionDB)
            .join(AnswerQuestionDB, AnswerQuestionDB.id == ResultsQuestionDB.answer_id)
            .join(QuestionDB, QuestionDB.id == question)
            .join(EruditeDB, EruditeDB.id == ResultsQuestionDB.erudite_id)
            .join(PlayerDB, PlayerDB.id == EruditeDB.player_id)
            .where(QuestionDB.is_hidden.is_(False), QuestionDB.is_deleted.is_(False),
                   ResultsQuestionDB.erudite_id != QuestionDB.author_id)
            .subquery()
        )
        total = func.count()
        wrong = total.filter(first_answers.c.is_correct.is_(False))
        return (
            select(first_answers.c.question_id.label('entity_id'), (100 * cast(wrong, Numeric) / total).label('score'),
                   wrong.label('count'), total.label('total'))
            .where(first_answers.c.attempt == 1)
            .group_by(first_answers.c.question_id)
            .having(total >= 20)
        )

    @staticmethod
    def metric_scores(kind: str):
        metrics = UserMetricsDB
        answers = metrics.answers_overall
        total = func.coalesce(answers['total'].as_integer(), 0)
        correct = func.coalesce(answers['correct'].as_integer(), 0)
        scores = {
            'messages': metrics.messages,
            'message_points': metrics.message_points,
            'answer_points': metrics.answer_points,
            'question_author_points': metrics.question_author_points,
            'total_points': metrics.message_points + metrics.answer_points + metrics.question_author_points,
            'questions_created': metrics.questions_created,
            'answers_overall.total': total,
            'answers_overall.correct': correct,
            'answers_overall.incorrect': total - correct,
            'answers_overall.longest_streak': func.coalesce(answers['longest_streak'].as_integer(), 0),
            'longest_activity_streak': metrics.longest_activity_streak,
        }
        if kind == 'achievement_points_earned':
            entity_id = AchievementWalletDB.user_id
            score = AchievementWalletDB.total_earned
        else:
            entity_id = metrics.user_id
            score = scores[kind]
        return select(entity_id.label('entity_id'), score.label('score'),
                      literal(None).label('count'), literal(None).label('total')).where(score > 0)

    async def ranked_rows(self, scores: Select, viewer, *, user_scores: bool):
        if user_scores:
            candidates = scores.subquery()
            scores = (
                select(*candidates.c)
                .join(UserDB, UserDB.id == candidates.c.entity_id)
                .where(UserDB._setting['hidden_top'].as_boolean().is_not(True))
            )
        scores = scores.cte('scores')
        score_order = scores.c.score.desc()
        ranked = select(
            *scores.c, func.rank().over(order_by=score_order).label('rank'),
            func.row_number().over(order_by=(score_order, scores.c.entity_id)).label('position'),
        ).subquery()
        is_viewer = ranked.c.entity_id == viewer if viewer is not None else literal(False)
        next_score = (
            select(func.min(scores.c.score)).where(scores.c.score > ranked.c.score)
            .correlate(ranked).scalar_subquery()
        )
        query = (
            select(*ranked.c, is_viewer.label('is_viewer'),
                   case((is_viewer, next_score - ranked.c.score)).label('gap'))
            .where((ranked.c.position <= LEADERBOARD_SIZE) | is_viewer)
            .order_by(ranked.c.position)
        )
        return (await self.session.execute(query)).all()

    async def names(self, kind: str, ids: list[int]) -> dict[int, str | None]:
        if kind in ('orgs', 'org_members'):
            return dict((await self.session.execute(select(OrganDB.id, OrganDB.name).where(OrganDB.id.in_(ids)))).all())
        if kind == 'questions':
            query = select(QuestionDB.id, QuestionDB.body).where(QuestionDB.id.in_(ids))
            return dict((await self.session.execute(query)).all())
        query = select(UserDB).where(UserDB.id.in_(ids)).options(
            lazyload('*'),
            load_only(UserDB.id, UserDB._name, UserDB._setting, UserDB.tg_id),
            joinedload(UserDB.tg_user).load_only(TgUserDB.fullname),
            joinedload(UserDB.ds_user).load_only(DsUserDB.global_name, DsUserDB.username),
        )
        return {user.id: user.name for user in await self.session.scalars(query)}
