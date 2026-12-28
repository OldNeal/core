import unittest
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from app.api.endpoints.question import question_delete, question_hide, question_limit
from app.exception.base import PermissionException
from app.logic.question import QuestionLogic
from app.logic.activity import MIN_ACTIVITY_POINTS_QUESTION
from app.service.question import QuestionService


class QuestionManagementTests(unittest.IsolatedAsyncioTestCase):
    async def test_limit_route_passes_context_through_service(self):
        service = QuestionService.__new__(QuestionService)
        service.logic = SimpleNamespace(get_daily_question_limit=AsyncMock(return_value={'ok': True}))
        request = SimpleNamespace(state=SimpleNamespace(chat_id=42))
        with patch('app.api.endpoints.question.QuestionService', return_value=service):
            result = await question_limit(request=request, user_id=1, server_id=None, session='session')
        self.assertEqual(result, {'ok': True})
        service.logic.get_daily_question_limit.assert_awaited_once_with(chat_id=42, server_id=None)

    async def test_daily_limit_includes_correct_answer_reward(self):
        logic = QuestionLogic.__new__(QuestionLogic)
        logic.user_id = 1
        logic.store = SimpleNamespace(question=SimpleNamespace(
            get_daily_taken_questions_limit=AsyncMock(return_value=(3, 60)),
        ))
        logic.dao = SimpleNamespace(session='session')
        with patch('app.logic.question.BuffEngine') as engine:
            engine.return_value.activity_amount = AsyncMock(return_value=125)
            result = await logic.get_daily_question_limit(chat_id=42)
            engine.return_value.activity_amount.assert_awaited_once_with(
                1, 'question_answer', MIN_ACTIVITY_POINTS_QUESTION, chat_id=42, server_id=None,
            )
        self.assertEqual(result.correct_answer_reward, 125)
        self.assertEqual((result.used, result.remaining, result.ttl), (3, 17, 60))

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
