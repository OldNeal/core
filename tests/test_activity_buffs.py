import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from app.logic.activity import ActivityLogic
from app.logic.buff_catalog import CATALOG
from app.logic.buff import BuffEngine


class ActivityBuffTests(unittest.IsolatedAsyncioTestCase):
    async def test_new_year_schedule_and_effects(self):
        engine = BuffEngine(object())
        engine.dao.relevant = AsyncMock(return_value=[])
        player = {'user_id': 1, 'organ_id': None, 'chat_id': None, 'server_id': None, 'sequence': None}
        for date, active in (
            (datetime(2026, 12, 27, 23, 59, 59, tzinfo=timezone.utc), False),
            (datetime(2026, 12, 28, tzinfo=timezone.utc), True),
            (datetime(2027, 1, 11, 23, 59, 59, tzinfo=timezone.utc), True),
            (datetime(2027, 1, 12, tzinfo=timezone.utc), False),
        ):
            with self.subTest(date=date), patch('app.logic.buff.now', return_value=date):
                rows = await engine.relevant(player)
                self.assertEqual(len(rows), 4 if active else 0)
                if active:
                    for action, expected in (('activity_message', 5), ('activity_voice', 2.5),
                                             ('question_answer', 50), ('activity_limit', 600)):
                        values, _ = engine.aggregate(rows, {**player, 'action': action})
                        self.assertEqual(sum(values.values()), expected)
                self.assertEqual(await engine.relevant(player, history=True), [])

    async def test_new_year_voice_rounds_after_batch(self):
        logic = ActivityLogic.__new__(ActivityLogic)
        logic.user = SimpleNamespace(id=1)
        logic.dao = SimpleNamespace(session=object())
        logic._reserve_daily_activity_points = AsyncMock(return_value=15)
        credit = AsyncMock(return_value=SimpleNamespace(model_dump=lambda **_: {'points': 15}))

        async def apply(user_id, action, callback, *args):
            result, _ = await callback({'new_year_voice': 2.5})
            return result

        with patch('app.logic.activity.BuffEngine') as engine, \
             patch('app.logic.activity.AnswerActivityPoints.model_validate', side_effect=lambda x: x), \
             patch('app.logic.activity.settings', SimpleNamespace(activity_points_factor=1)):
            engine.return_value._apply = apply
            await logic._award_activity_effects('activity_voice', 2, 5, credit)
        logic._reserve_daily_activity_points.assert_awaited_once_with(15, allow_partial=True)

    async def test_limit_response_uses_effective_message_reward(self):
        logic = ActivityLogic.__new__(ActivityLogic)
        logic.user_id = 1
        logic.user = SimpleNamespace(id=1)
        logic.get_user = AsyncMock(return_value=logic.user)
        logic.dao = SimpleNamespace(session=object())
        logic.store = SimpleNamespace(activity=SimpleNamespace(
            get_activity_points_limit=AsyncMock(return_value=(40, 100)),
        ))
        logic._activity_limit = AsyncMock(return_value=1500)
        logic.return_query_body = lambda user: user
        with patch('app.logic.activity.BuffEngine') as engine, \
             patch('app.logic.activity.AnswerActivityPointsLimit', side_effect=lambda **kwargs: kwargs), \
             patch('app.logic.activity.settings', SimpleNamespace(activity_points_factor=2)):
            engine.return_value.activity_amount = AsyncMock(return_value=15)
            result = await logic.get_activity_points_limit()
        self.assertEqual((result['limit'], result['remaining'], result['points_per_message']), (1500, 1460, 30))
        engine.return_value.activity_amount.assert_awaited_once_with(1, 'activity_message', 10)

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
