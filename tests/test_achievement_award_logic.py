import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from app.logic.achievement import AchievementLogic


class AchievementAwardLogicTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_new_awards_credit_points_and_schedule_milestones(self):
        logic = object.__new__(AchievementLogic)
        logic.dao = SimpleNamespace(achievement=SimpleNamespace(
            award=AsyncMock(return_value={'unknown'}), record_points=AsyncMock(),
        ))
        logic._change_points = AsyncMock()
        logic.award_points_milestones = AsyncMock()
        result = await logic.award(1, {'unknown': 7, 'already_awarded': 3})
        self.assertEqual(result, {'unknown'})
        logic._change_points.assert_awaited_once_with(1, 7)
        logic.dao.achievement.record_points.assert_awaited_once_with(1, 7)
        logic.award_points_milestones.assert_awaited_once_with(1)

    async def test_duplicate_award_has_no_effects(self):
        logic = object.__new__(AchievementLogic)
        logic.dao = SimpleNamespace(achievement=SimpleNamespace(
            award=AsyncMock(return_value=set()), record_points=AsyncMock(),
        ))
        logic._change_points = AsyncMock()
        logic.award_points_milestones = AsyncMock()
        self.assertEqual(await logic.award(1, {'unknown': 7}), set())
        logic._change_points.assert_not_awaited()
        logic.dao.achievement.record_points.assert_not_awaited()
        logic.award_points_milestones.assert_not_awaited()
