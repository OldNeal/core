import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from app.logic.question import QuestionLogic
from app.validate.api.base import AnswerUserBody


class QuestionVisibilityTests(unittest.IsolatedAsyncioTestCase):
    async def test_question_and_summary_include_actual_visibility(self):
        logic = QuestionLogic.__new__(QuestionLogic)
        for hidden in (False, True):
            with self.subTest(hidden=hidden):
                question = SimpleNamespace(
                    id=1, body='Question', description=None, tags=[], answers=[],
                    is_hidden=hidden, rating=1000, rating_deviation=350, rating_volatility=0.06,
                )
                self.assertIs(logic.question_body(question).model_dump()['is_hidden'], hidden)
                summaries = await logic.questions_response([question])
                self.assertIs(summaries[0].model_dump()['is_hidden'], hidden)

    async def test_statistics_include_hidden_status(self):
        logic = QuestionLogic.__new__(QuestionLogic)
        logic.user_id = 1
        logic.check_question = AsyncMock(return_value=SimpleNamespace(author_id=7, tags=[], is_hidden=True))
        logic.get_user = AsyncMock(return_value=SimpleNamespace(player=SimpleNamespace(erudite=SimpleNamespace(id=7))))
        logic.dao = SimpleNamespace(question=SimpleNamespace(answer_statistics=AsyncMock(return_value=[])))
        logic.return_query_body = lambda user: AnswerUserBody.model_construct(user_id=1)
        response = await logic.statistics(1)
        self.assertTrue(response.model_dump()['is_hidden'])
