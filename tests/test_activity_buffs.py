import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from app.logic.activity import ActivityLogic
from app.logic.buff_catalog import CATALOG


class ActivityBuffTests(unittest.IsolatedAsyncioTestCase):
    async def test_rewards_and_limit_control_consumption(self):
        for action, key, base, count, credited, expected_amount, expected_used in (
            ('activity_message', 'message_reward', 10, 3, 45, 45, True),
            ('activity_voice', 'voice_reward', 5, 4, 32, 32, True),
            ('activity_message', 'message_reward', 10, 3, 20, 45, False),
        ):
            with self.subTest(action=action, credited=credited):
                logic = ActivityLogic.__new__(ActivityLogic)
                logic.user = SimpleNamespace(id=1)
                logic.dao = SimpleNamespace(session=object())
                logic._reserve_daily_activity_points = AsyncMock(return_value=credited)
                credit = AsyncMock(return_value=SimpleNamespace(model_dump=lambda **_: {'points': credited}))
                used = []

                async def apply(user_id, actual_action, callback, *args):
                    self.assertEqual(actual_action, action)
                    result, applied = await callback({key: CATALOG[key].default_magnitude})
                    used.extend(applied)
                    return result

                with patch('app.logic.activity.BuffEngine') as engine, \
                     patch('app.logic.activity.AnswerActivityPoints.model_validate', side_effect=lambda x: x), \
                     patch('app.logic.activity.settings', SimpleNamespace(activity_points_factor=1)):
                    engine.return_value._apply = apply
                    result = await logic._award_activity_effects(action, count, base, credit)
                logic._reserve_daily_activity_points.assert_awaited_once_with(expected_amount, allow_partial=True)
                credit.assert_awaited_once_with(count, credited)
                self.assertEqual(result['points'], credited)
                self.assertEqual(bool(used), expected_used)
