from datetime import date
from typing import Literal

from app.validate.api.base import AnswerBaseBody, BaseAPIValidate


LeaderboardKind = Literal['orgs', 'streak', 'authors', 'questions', 'chess']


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
    beyonders: int
    members: int
    organs: int
    paths: int
    gas: int
    news_papers: int
    questions: int
    activity_points_all_time: int
