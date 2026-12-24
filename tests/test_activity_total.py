import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from app.logic.activity import ActivityLogic


class ActivityTotalTests(unittest.IsolatedAsyncioTestCase):
    async def test_rewards_increase_global_total_and_zero_does_not(self):
        logic = ActivityLogic.__new__(ActivityLogic)
        sketch = SimpleNamespace(id=3, all_counts_all_time=100)
        inventory = SimpleNamespace(id=7)
        logic.dao = SimpleNamespace(
            user=SimpleNamespace(lock_inventories=AsyncMock(return_value=True)),
            inventory=SimpleNamespace(query_by_user_id=AsyncMock(return_value=inventory)),
            item_sketch=SimpleNamespace(lock_by_tag=AsyncMock(return_value=sketch)),
        )
        logic._activity_point_sketch = AsyncMock(return_value=sketch)
        logic._item_stacks = AsyncMock(return_value=[])
        logic._credit_item = AsyncMock()
        user = SimpleNamespace(id=1)

        await logic.change_activity_points(user, 25, 'reward', notify=False)
        self.assertEqual(sketch.all_counts_all_time, 125)
        logic.dao.item_sketch.lock_by_tag.assert_awaited_once_with('activity_point')

        await logic.change_activity_points(user, 0, 'reward', notify=False)
        self.assertEqual(sketch.all_counts_all_time, 125)
        self.assertEqual(logic.dao.item_sketch.lock_by_tag.await_count, 1)
