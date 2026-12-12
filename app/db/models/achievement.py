from datetime import date

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, JSON, String, UniqueConstraint, false
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class UserMetricsDB(Base):
    user_id: Mapped[int] = mapped_column(ForeignKey('UserDB.id', ondelete='CASCADE'), unique=True)
    message_points: Mapped[int] = mapped_column(BigInteger, default=0, server_default='0')
    answer_points: Mapped[int] = mapped_column(BigInteger, default=0, server_default='0')
    question_author_points: Mapped[int] = mapped_column(BigInteger, default=0, server_default='0')
    messages: Mapped[int] = mapped_column(BigInteger, default=0, server_default='0')
    questions_created: Mapped[int] = mapped_column(BigInteger, default=0, server_default='0')
    last_active_day: Mapped[date | None]
    activity_streak_length: Mapped[int] = mapped_column(default=0, server_default='0')
    longest_activity_streak: Mapped[int] = mapped_column(default=0, server_default='0')
    newspaper_notifies: Mapped[int] = mapped_column(BigInteger, default=0, server_default='0')
    last_newspaper_notify_day: Mapped[date | None]
    newspaper_notify_streak_length: Mapped[int] = mapped_column(default=0, server_default='0')
    longest_newspaper_notify_streak: Mapped[int] = mapped_column(default=0, server_default='0')
    answers_overall: Mapped[dict[str, int]] = mapped_column(JSON, default=dict, server_default='{}')
    answers_by_difficulty: Mapped[dict[str, dict[str, int]]] = mapped_column(JSON, default=dict, server_default='{}')
    history_restored: Mapped[bool] = mapped_column(server_default=false())

    @property
    def total_points(self) -> int:
        return self.message_points + self.answer_points + self.question_author_points

    @property
    def total_answers(self) -> int:
        return sum(metrics['total'] for metrics in self.answers_by_difficulty.values())


class UserActivityDayDB(Base):
    __table_args__ = (UniqueConstraint('user_id', 'day'),)

    user_id: Mapped[int] = mapped_column(ForeignKey('UserDB.id', ondelete='CASCADE'))
    day: Mapped[date]


class UserAchievementDB(Base):
    __table_args__ = (
        UniqueConstraint('user_id', 'achievement_code'),
        UniqueConstraint('user_id', 'showcase_position'),
        CheckConstraint('showcase_position BETWEEN 1 AND 3', name='ck_achievement_showcase_position'),
    )

    user_id: Mapped[int] = mapped_column(ForeignKey('UserDB.id', ondelete='CASCADE'))
    achievement_code: Mapped[str] = mapped_column(String(64))
    points: Mapped[int]
    # created_at is the date the achievement was awarded.
    showcase_position: Mapped[int | None]


class AchievementWalletDB(Base):
    user_id: Mapped[int] = mapped_column(ForeignKey('UserDB.id', ondelete='CASCADE'), unique=True)
    total_earned: Mapped[int] = mapped_column(BigInteger, default=0, server_default='0')
    total_spent: Mapped[int] = mapped_column(BigInteger, default=0, server_default='0')
