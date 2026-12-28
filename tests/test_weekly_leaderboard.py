import unittest
from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from app.service import weekly_leaderboard as weekly


class WeeklyLeaderboardTest(unittest.IsolatedAsyncioTestCase):
    async def test_payout_snapshots_all_boards_before_awarding(self):
        session = AsyncMock()
        session.scalar.return_value = None
        dao = MagicMock()
        row = SimpleNamespace(entity_id=42, position=1, rank=1, score=100)
        dao.leaderboard.ranked_rows = AsyncMock(return_value=[row])
        awards = AsyncMock()
        buffs = AsyncMock()
        events = []

        async def rankings(*args):
            events.append('rank')
            return [row]

        async def grant(*args, **kwargs):
            events.append('award')

        dao.leaderboard.ranked_rows.side_effect = rankings
        awards.grant_resource_reward.side_effect = grant
        with patch.object(weekly, 'DAO', return_value=dao), \
             patch.object(weekly, 'score_query', return_value=object()), \
             patch.object(weekly, 'AchievementLogic', return_value=awards), \
             patch.object(weekly, 'OrganQuestLogic'), \
             patch.object(weekly, 'BuffEngine', return_value=buffs), \
             patch.object(weekly, 'get_args', return_value=('messages', 'quiz_rating')):
            self.assertTrue(await weekly.award_week(session, date(2026, 12, 21)))
        self.assertEqual(events, ['rank', 'rank', 'award', 'award'])
        self.assertEqual(awards.grant_resource_reward.await_count, 2)
        self.assertEqual(buffs.grant.await_count, 6)
        definitions = [call.args[0].definition for call in buffs.grant.await_args_list]
        self.assertEqual(definitions, ['answer_reward', 'message_reward', 'voice_reward'] * 2)
        self.assertEqual(buffs.grant.await_args.args[0].duration_seconds, 604800)

    async def test_existing_week_does_not_award_again(self):
        session = AsyncMock()
        session.scalar.return_value = date(2026, 12, 21)
        with patch.object(weekly, 'DAO') as dao:
            self.assertFalse(await weekly.award_week(session, date(2026, 12, 21)))
        dao.assert_not_called()

    def test_weekly_boards_use_completed_week(self):
        dao = MagicMock()
        start, end = date(2026, 12, 21), date(2026, 12, 28)
        weekly.score_query(dao, 'orgs', start, end)
        dao.organ_activity.assert_called_once_with(start, date(2026, 12, 27))
        weekly.score_query(dao, 'authors', start, end)
        dao.question_authors.assert_called_once_with(weekly._utc_midnight(start), weekly._utc_midnight(end))

    def test_limit_prefers_places_and_counts_distinct_boards_per_recipient(self):
        def winner(kind, recipient, position, entity_id=None):
            return {'kind': kind, 'recipient': recipient, 'position': position,
                    'entity_id': entity_id if entity_id is not None else recipient}

        candidates = [
            winner('messages', 7, 3), winner('quiz_rating', 7, 1),
            winner('questions', 7, 2, 101), winner('questions', 7, 1, 102),
            winner('authors', 7, 1), winner('orgs', 7, 1),
            winner('messages', 8, 1),
        ]
        selected = weekly.limit_winners(candidates)
        personal = [row for row in selected if row['recipient'] == 7 and row['kind'] != 'orgs']
        self.assertEqual([(row['kind'], row['position']) for row in personal],
                         [('authors', 1), ('questions', 1), ('quiz_rating', 1)])
        self.assertIn(winner('orgs', 7, 1), selected)
        self.assertIn(winner('messages', 8, 1), selected)
