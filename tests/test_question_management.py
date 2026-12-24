import unittest
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from app.api.endpoints.question import question_delete, question_hide
from app.exception.base import PermissionException
from app.logic.question import QuestionLogic


class QuestionManagementTests(unittest.IsolatedAsyncioTestCase):
    def make_logic(self, *, author=True, admin=False):
        logic = QuestionLogic.__new__(QuestionLogic)
        logic.user_id = 1
        logic.is_admin = admin
        erudite = SimpleNamespace(id=7 if author else 8)
        player_future = asyncio.get_running_loop().create_future()
        player_future.set_result(None)
        erudite_future = asyncio.get_running_loop().create_future()
        erudite_future.set_result(None)
        player = SimpleNamespace(erudite=erudite, awaitable_attrs=SimpleNamespace(erudite=erudite_future))
        user = SimpleNamespace(player=player, awaitable_attrs=SimpleNamespace(player=player_future))
        question = SimpleNamespace(author_id=7, is_hidden=False, is_deleted=False)
        logic.check_question = AsyncMock(return_value=question)
        logic.get_user = AsyncMock(return_value=user)
        logic.dao = SimpleNamespace(flush=AsyncMock())
        return logic, question

    async def test_author_and_admin_can_hide_and_delete(self):
        for admin in (False, True):
            for action in ('hide', 'delete'):
                with self.subTest(admin=admin, action=action):
                    logic, question = self.make_logic(author=not admin, admin=admin)
                    result = await getattr(logic, f'{action}_question')(1)
                    self.assertTrue(question.is_hidden)
                    self.assertEqual(question.is_deleted, action == 'delete')
                    self.assertEqual(result, {'hidden' if action == 'hide' else 'deleted': True})
                    logic.dao.flush.assert_awaited_once()

    async def test_other_user_cannot_hide_or_delete(self):
        for action in ('hide', 'delete'):
            with self.subTest(action=action):
                logic, question = self.make_logic(author=False)
                with self.assertRaises(PermissionException):
                    await getattr(logic, f'{action}_question')(1)
                self.assertFalse(question.is_hidden)
                self.assertFalse(question.is_deleted)
                logic.dao.flush.assert_not_awaited()

    async def test_routes_forward_admin_flag(self):
        for route, action in ((question_hide, 'hide'), (question_delete, 'delete')):
            with self.subTest(action=action), patch('app.api.endpoints.question.QuestionService') as factory:
                setattr(factory.return_value, f'{action}_question', AsyncMock(return_value={'ok': True}))
                result = await route(user_id=1, question_id=2, is_admin=True, session='session')
                factory.assert_called_once_with('session', user_id=1, is_admin=True)
                self.assertEqual(result, {'ok': True})
