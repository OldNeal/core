import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from app.logic.beyonder import BeyonderLogic


class AdvancementLockOrderTests(unittest.IsolatedAsyncioTestCase):
    async def test_history_lock_precedes_user_access(self):
        for method, args, access in (
            ('drink', (), 'get_user'),
            ('upseq', (), 'get_user'),
            ('create_advancement', (None,), '_advancement_user_id'),
        ):
            with self.subTest(method=method):
                calls = []
                async def lock():
                    calls.append('history')
                async def stop(*args, **kwargs):
                    calls.append('user')
                    raise RuntimeError('stop')
                logic = object.__new__(BeyonderLogic)
                logic.dao = SimpleNamespace(achievement=SimpleNamespace(lock_history_awards=lock))
                logic.purpose_user_id = 1
                logic.check_exist_seq = Mock()
                logic.check_permission = Mock()
                setattr(logic, access, AsyncMock(side_effect=stop))
                with self.assertRaisesRegex(RuntimeError, 'stop'):
                    await getattr(logic, method)(*args)
                self.assertEqual(calls, ['history', 'user'])
