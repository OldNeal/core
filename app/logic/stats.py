from datetime import UTC, date, datetime, time, timedelta

from app.db.dao.leaderboard import LEADERBOARD_SIZE
from app.logic.achievement import MOSCOW
from app.validate.api.beyonder import AnswerBeyonderInfo
from app.logic.activity import ActivityLogic
from app.validate.api.stats import AnswerAllStats, AnswerGlobalMetrics, AnswerLeaderboard, LeaderboardEntry, LeaderboardKind, AnswerSequenceBeyonders


def _utc_midnight(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=MOSCOW).astimezone(UTC).replace(tzinfo=None)


class StatsLogic(ActivityLogic):
    async def global_metrics(self) -> AnswerGlobalMetrics:
        return AnswerGlobalMetrics(**await self.dao.user_metrics.global_stats())

    async def all(self):
        activity_point_sketch = await self._activity_point_sketch()
        return AnswerAllStats(
            users=await self.dao.user.count(),
            tg_users=await self.dao.tguser.count(),
            ds_users=await self.dao.ds_user.count(),
            beyonders=await self.dao.beyonder.count(),
            members=await self.dao.member.count(),
            organs=await self.dao.organ.count(),
            paths=await self.dao.path.count(),
            gas=await self.dao.greatancient.count(),
            news_papers=await self.dao.news_paper.count(),
            questions=await self.dao.question.count(),
            activity_points_all_time=activity_point_sketch.all_counts_all_time,
        )

    async def leaderboard(self, kind: LeaderboardKind) -> AnswerLeaderboard:
        now = datetime.now(MOSCOW)
        today = now.date()
        week_start = today - timedelta(days=today.weekday())
        dao = self.dao.leaderboard
        start = end = None
        viewer = self.user_id

        match kind:
            case 'orgs':
                start, end = week_start, week_start + timedelta(days=6)
                scores = dao.organ_activity(start, today)
                viewer = dao.viewer_organ(self.user_id) if self.user_id is not None else None
            case 'org_members':
                scores = dao.organ_members()
                viewer = dao.viewer_organ(self.user_id) if self.user_id is not None else None
            case 'streak':
                scores = dao.activity_streaks(today)
            case 'authors':
                start, end = week_start, week_start + timedelta(days=6)
                scores = dao.question_authors(_utc_midnight(start), now.astimezone(UTC).replace(tzinfo=None))
            case 'questions':
                scores = dao.hardest_questions()
                viewer = None
            case 'activity_points':
                scores = dao.activity_point_balances()
            case 'quiz_rating':
                scores = dao.player_ratings()
            case _:
                scores = dao.metric_scores(kind)

        rows = await dao.ranked_rows(scores, viewer)
        names = await dao.names(kind, [row.entity_id for row in rows]) if rows else {}
        board = AnswerLeaderboard(entries=[], period_start=start, period_end=end)
        for row in rows:
            entry = LeaderboardEntry(
                entity_id=row.entity_id, name=names.get(row.entity_id) or f'#{row.entity_id}',
                rank=row.rank, score=row.score, count=row.count, total=row.total,
            )
            if row.position <= LEADERBOARD_SIZE:
                board.entries.append(entry)
            if row.is_viewer:
                board.personal = entry
                board.gap = row.gap
        return board

    async def sequence_beyonders(self, sequence: int, page: int, per_page: int) -> AnswerSequenceBeyonders:
        users, count = await self.dao.user.get_beyonders_by_sequence_paginated(sequence, page, per_page)
        beyonders = []
        for user in users:
            body = self.return_query_body(user)
            beyonders.append(AnswerBeyonderInfo(user=body, purpose=body).to_query(user))
        return AnswerSequenceBeyonders(
            beyonders=beyonders, count=count, page=self.pagination(page, per_page, count),
        )
