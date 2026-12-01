from dataclasses import asdict, dataclass
from datetime import date, datetime
from zoneinfo import ZoneInfo

from app.db.models.achievement import UserMetricsDB
from app.exception.base import UserDontFind
from app.logging.achievement import MESSAGE_REWARD, REWARD_FIELDS


MOSCOW = ZoneInfo('Europe/Moscow')


@dataclass
class AnswerMetrics:
    total: int = 0
    correct: int = 0
    streak: int = 0
    longest_streak: int = 0
    leading_streak: int = 0

    def record(self, correct: bool):
        if correct:
            if self.total == self.correct:
                self.leading_streak += 1
            self.correct += 1
            self.streak += 1
            self.longest_streak = max(self.longest_streak, self.streak)
        else:
            self.streak = 0
        self.total += 1

    def followed_by(self, newer: 'AnswerMetrics') -> 'AnswerMetrics':
        # A streak can cross the import boundary only through the newer prefix.
        return AnswerMetrics(
            total=self.total + newer.total,
            correct=self.correct + newer.correct,
            streak=self.streak + newer.streak if newer.total == newer.correct else newer.streak,
            longest_streak=max(self.longest_streak, newer.longest_streak, self.streak + newer.leading_streak),
            leading_streak=self.leading_streak + newer.leading_streak if self.total == self.correct else self.leading_streak,
        )


def _within_activity_window(previous: date | None, today: date) -> bool:
    return previous is not None and 0 <= (today - previous).days <= 2


class AchievementLogic:
    def __init__(self, dao):
        self.dao = dao

    async def lock_user(self, user_id: int):
        if not await self.dao.user.lock_inventories(user_id):
            raise UserDontFind()

    async def record_reward(self, user_id: int, reason: str, points: int, *, message_count: int = 0):
        metrics = await self.dao.user_metrics.get_or_create(user_id)
        if reason == MESSAGE_REWARD:
            metrics.messages += max(message_count, 0)
        if points <= 0:
            return
        field = REWARD_FIELDS[reason]
        setattr(metrics, field, getattr(metrics, field) + points)
        today = datetime.now(MOSCOW).date()
        if metrics.last_active_day != today:
            await self.dao.user_metrics.add_activity_days(user_id, {today})
            if metrics.last_active_day is not None and today < metrics.last_active_day:
                await self.rebuild_activity_streak(metrics)
            else:
                self.advance_activity_day(metrics, today)

    async def record_answer(self, user_id: int, difficulty: int, correct: bool):
        metrics = await self.dao.user_metrics.get_or_create(user_id)
        overall = AnswerMetrics(**metrics.answers_overall)
        overall.record(correct)
        metrics.answers_overall = asdict(overall)
        key = str(difficulty)
        answers = AnswerMetrics(**metrics.answers_by_difficulty.get(key, {}))
        answers.record(correct)
        metrics.answers_by_difficulty = metrics.answers_by_difficulty | {key: asdict(answers)}

    async def record_question_created(self, user_id: int):
        metrics = await self.dao.user_metrics.get_or_create(user_id)
        metrics.questions_created += 1

    async def record_newspaper_notify(self, user_id: int):
        await self.lock_user(user_id)
        metrics = await self.dao.user_metrics.get_or_create(user_id)
        metrics.newspaper_notifies += 1
        today = datetime.now(MOSCOW).date()
        if metrics.last_newspaper_notify_day != today:
            length = self.current_newspaper_notify_streak(metrics, today) + 1
            metrics.newspaper_notify_streak_length = length
            metrics.longest_newspaper_notify_streak = max(metrics.longest_newspaper_notify_streak, length)
            metrics.last_newspaper_notify_day = today

    @staticmethod
    def current_newspaper_notify_streak(metrics: UserMetricsDB, today: date | None = None) -> int:
        today = today or datetime.now(MOSCOW).date()
        if _within_activity_window(metrics.last_newspaper_notify_day, today):
            return metrics.newspaper_notify_streak_length
        return 0

    @staticmethod
    def current_activity_streak(metrics: UserMetricsDB, today: date | None = None) -> int:
        # Evaluate expiry at read time so the Moscow date boundary needs no background job.
        today = today or datetime.now(MOSCOW).date()
        return metrics.activity_streak_length if _within_activity_window(metrics.last_active_day, today) else 0

    @staticmethod
    def advance_activity_day(metrics: UserMetricsDB, day: date):
        metrics.activity_streak_length = AchievementLogic.current_activity_streak(metrics, day) + 1
        metrics.longest_activity_streak = max(metrics.longest_activity_streak, metrics.activity_streak_length)
        metrics.last_active_day = day

    async def rebuild_activity_streak(self, metrics: UserMetricsDB):
        metrics.last_active_day = None
        metrics.activity_streak_length = 0
        metrics.longest_activity_streak = 0
        for day in await self.dao.user_metrics.activity_days(metrics.user_id):
            self.advance_activity_day(metrics, day)

    async def restore(
        self,
        metrics: UserMetricsDB,
        rewards: list[tuple[datetime, str, int]],
        points_per_message: int,
    ) -> bool:
        user_id = metrics.user_id
        old_answers = await self.dao.user_metrics.historical_answers(user_id)
        old_questions = await self.dao.user_metrics.historical_questions_created(user_id)
        if not (rewards or old_answers or old_questions):
            return False

        days = set()
        for occurred_at, reason, points in rewards:
            field = REWARD_FIELDS[reason]
            setattr(metrics, field, getattr(metrics, field) + points)
            days.add(occurred_at.astimezone(MOSCOW).date())
            if reason == MESSAGE_REWARD and points_per_message > 0 and points % points_per_message == 0:
                metrics.messages += points // points_per_message
        await self.dao.user_metrics.add_activity_days(user_id, days)
        await self.rebuild_activity_streak(metrics)

        overall = AnswerMetrics()
        answers_by_difficulty: dict[str, AnswerMetrics] = {}
        for difficulty, correct in old_answers:
            overall.record(correct)
            key = str(difficulty)
            if key not in answers_by_difficulty:
                answers_by_difficulty[key] = AnswerMetrics()
            answers_by_difficulty[key].record(correct)

        combined = metrics.answers_by_difficulty.copy()
        for key, historical in answers_by_difficulty.items():
            live = AnswerMetrics(**combined.get(key, {}))
            combined[key] = asdict(historical.followed_by(live))
        metrics.answers_by_difficulty = combined
        metrics.answers_overall = asdict(overall.followed_by(AnswerMetrics(**metrics.answers_overall)))
        metrics.questions_created += old_questions
        metrics.history_restored = True
        return True
