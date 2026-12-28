from datetime import date
from typing import Literal

from app.validate.api.base import AnswerBaseBody, BaseAPIValidate, Page
from app.validate.api.beyonder import AnswerBeyonderInfo


LeaderboardKind = Literal[
    'orgs', 'org_members', 'streak', 'authors', 'questions', 'quiz_rating',
    'messages', 'message_points', 'answer_points', 'question_author_points',
    'total_points', 'questions_created', 'answers_overall.total',
    'answers_overall.correct', 'answers_overall.incorrect', 'answers_overall.longest_streak',
    'longest_activity_streak',
    'achievement_points_earned', 'activity_points',
]


class LeaderboardEntry(BaseAPIValidate):
    entity_id: int
    name: str
    rank: int
    score: float
    count: int | None = None
    total: int | None = None


class AnswerLeaderboard(AnswerBaseBody):
    entries: list[LeaderboardEntry]
    personal: LeaderboardEntry | None = None
    gap: float | None = None
    period_start: date | None = None
    period_end: date | None = None


class AnswerAllStats(AnswerBaseBody):
    users: int
    tg_users: int
    ds_users: int
    beyonders: int
    members: int
    organs: int
    paths: int
    gas: int
    news_papers: int
    questions: int
    activity_points_all_time: int


class AnswerGlobalMetrics(AnswerBaseBody):
    messages: int
    message_points: int
    answer_points: int
    question_author_points: int
    total_points: int
    questions_created: int
    answers_total: int
    answers_correct: int
    answers_incorrect: int
    longest_answer_streak: int
    longest_activity_streak: int
    achievement_points_earned: int


class AnswerSequenceBeyonders(AnswerBaseBody):
    beyonders: list[AnswerBeyonderInfo]
    count: int
    page: Page
