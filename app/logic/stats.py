from datetime import UTC, date, datetime, time, timedelta

from app.db.dao.leaderboard import LEADERBOARD_SIZE
from app.logic.achievement import MOSCOW
from app.logic.activity import ActivityLogic
from app.validate.api.stats import AnswerAllStats, AnswerLeaderboard, LeaderboardEntry, LeaderboardKind


def _utc_midnight(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=MOSCOW).astimezone(UTC).replace(tzinfo=None)


class StatsLogic(ActivityLogic):
    async def all(self):
        activity_point_sketch = await self._activity_point_sketch()
        return AnswerAllStats(
            users=await self.dao.user.count(),
            tg_users=await self.dao.tguser.count(),
            beyonders=await self.dao.beyonder.count(),
            members=await self.dao.member.count(),
            organs=await self.dao.organ.count(),
            paths=await self.dao.path.count(),
            gas=await self.dao.greatancient.count(),
            news_papers=await self.dao.news_paper.count(),
            questions=await self.dao.question.count(),
            activity_points_all_time=activity_point_sketch.all_counts_all_time
        )

    async def leaderboard(self, kind: LeaderboardKind) -> AnswerLeaderboard:
        now = datetime.now(MOSCOW)
        today = now.date()
        week_start = today - timedelta(days=today.weekday())
        month_start = today.replace(day=1)
        next_month = (month_start + timedelta(days=32)).replace(day=1)
        dao = self.dao.leaderboard
        start = end = None
        viewer = self.user_id

        match kind:
            case 'orgs':
                start, end = week_start, week_start + timedelta(days=6)
                scores = dao.organ_activity(start, today)
                viewer = dao.viewer_organ(self.user_id) if self.user_id is not None else None
            case 'streak':
                scores = dao.activity_streaks(today)
            case 'authors':
                start, end = week_start, week_start + timedelta(days=6)
                scores = dao.question_authors(_utc_midnight(start), now.astimezone(UTC).replace(tzinfo=None))
            case 'questions':
                scores = dao.hardest_questions()
                viewer = None
            case 'chess':
                start, end = month_start, next_month - timedelta(days=1)
                scores = dao.chess_scores(_utc_midnight(start), _utc_midnight(next_month))

        rows = await dao.ranked_rows(scores, viewer, user_scores=kind in ('streak', 'authors', 'chess'))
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
