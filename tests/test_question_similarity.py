import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from app.exception.llm import LLMResponseException
from app.logic.question import QuestionLogic


class QuestionSimilarityTests(unittest.IsolatedAsyncioTestCase):
    async def test_jev_scores_questions_and_uses_apinex(self):
        logic = QuestionLogic.__new__(QuestionLogic)
        logic.dao = SimpleNamespace(question=SimpleNamespace(visible_question_texts=AsyncMock(
            return_value=[(1, 'Название седьмой последовательности'), (2, 'Как дела?')],
        )))
        client = AsyncMock()
        client.decide.return_value = {'answers': {'1': {'noul': 0.9}, '2': {'noul': 0.1}}}
        with patch('app.logic.question.LLMClient') as factory:
            factory.return_value.__aenter__.return_value = client
            result = await logic.similar('Как называется 7 последовательность?', backend='jev')
        factory.assert_called_once_with(provider='apinex')
        self.assertEqual([(q.question_id, q.similarity, q.method) for q in result.questions], [(1, 0.9, 'ai')])
        self.assertTrue(result.ai_used)
        self.assertEqual(client.decide.await_args.args[1]['1']['type'], 'noul')

    async def test_invalid_jev_answer_uses_math(self):
        logic = QuestionLogic.__new__(QuestionLogic)
        logic.dao = SimpleNamespace(question=SimpleNamespace(visible_question_texts=AsyncMock(
            return_value=[(1, 'Текст вопроса')],
        )))
        client = AsyncMock()
        client.decide.return_value = {'answers': {}}
        with patch('app.logic.question.LLMClient') as factory:
            factory.return_value.__aenter__.return_value = client
            result = await logic.similar('Текст вопроса!', backend='jev')
        self.assertEqual(result.questions[0].method, 'math')

    async def test_exact_match_does_not_require_model(self):
        logic = QuestionLogic.__new__(QuestionLogic)
        logic.dao = SimpleNamespace(question=SimpleNamespace(visible_question_texts=AsyncMock(
            return_value=[(1, 'Что Скованный может медленно делать с врагами?')],
        )))
        with patch('app.logic.question.LLMClient') as factory:
            result = await logic.similar('  ЧТО Скованный может медленно делать с врагами?  ')
        factory.assert_not_called()
        self.assertEqual([(q.question_id, q.similarity) for q in result.questions], [(1, 1.0)])
        self.assertEqual(result.questions[0].method, 'math')
        self.assertFalse(result.ai_used)

    async def test_exact_match_survives_model_failure(self):
        logic = QuestionLogic.__new__(QuestionLogic)
        logic.dao = SimpleNamespace(question=SimpleNamespace(visible_question_texts=AsyncMock(
            return_value=[(1, 'Вопрос'), (2, 'Другой вопрос')],
        )))
        client = AsyncMock()
        client.chat_json.side_effect = LLMResponseException()
        with patch('app.logic.question.LLMClient') as factory:
            factory.return_value.__aenter__.return_value = client
            result = await logic.similar('Вопрос')
        self.assertEqual([(q.question_id, q.similarity) for q in result.questions], [(1, 1.0)])
        self.assertFalse(result.ai_used)

    async def test_semantic_scores_are_filtered_and_sorted(self):
        logic = QuestionLogic.__new__(QuestionLogic)
        logic.dao = SimpleNamespace(question=SimpleNamespace(visible_question_texts=AsyncMock(
            return_value=[(1, 'Как дела?'), (2, 'Как называется седьмая последовательность?')],
        )))
        client = AsyncMock()
        client.chat_json.return_value = [
            {'id': 1, 'similarity': 0.1}, {'id': 2, 'similarity': 0.95},
        ]
        with patch('app.logic.question.LLMClient') as factory:
            factory.return_value.__aenter__.return_value = client
            result = await logic.similar('Название 7-й последовательности')
        self.assertEqual([(q.question_id, q.similarity) for q in result.questions], [(2, 0.95)])
        self.assertEqual(result.questions[0].method, 'ai')
        self.assertTrue(result.ai_used)

    async def test_invalid_model_response_falls_back_to_math(self):
        logic = QuestionLogic.__new__(QuestionLogic)
        logic.dao = SimpleNamespace(question=SimpleNamespace(visible_question_texts=AsyncMock(return_value=[(1, 'Вопрос')])))
        client = AsyncMock()
        client.chat_json.return_value = [{'id': 1, 'similarity': 2}]
        with patch('app.logic.question.LLMClient') as factory:
            factory.return_value.__aenter__.return_value = client
            result = await logic.similar('Вопрос!')
        self.assertEqual([(q.question_id, q.similarity, q.method) for q in result.questions], [(1, 0.8, 'math')])
        self.assertFalse(result.ai_used)

    async def test_minimum_similarity_is_enforced_for_ai_and_math(self):
        logic = QuestionLogic.__new__(QuestionLogic)
        logic.dao = SimpleNamespace(question=SimpleNamespace(visible_question_texts=AsyncMock(
            return_value=[(1, 'Непохожий вопрос')],
        )))
        client = AsyncMock()
        client.chat_json.return_value = [{'id': 1, 'similarity': 0.49}]
        with patch('app.logic.question.LLMClient') as factory:
            factory.return_value.__aenter__.return_value = client
            result = await logic.similar('Совсем другой текст', min_similarity=0)
            self.assertEqual([(q.question_id, q.similarity) for q in result.questions], [(1, 0.49)])
            client.chat_json.side_effect = LLMResponseException()
            result = await logic.similar('Совсем другой текст', min_similarity=0)
        self.assertEqual([q.question_id for q in result.questions], [1])
        self.assertFalse(result.ai_used)

    async def test_unavailable_model_uses_math_for_all_questions(self):
        logic = QuestionLogic.__new__(QuestionLogic)
        logic.dao = SimpleNamespace(question=SimpleNamespace(visible_question_texts=AsyncMock(
            return_value=[(1, 'Как называется седьмая последовательность?'), (2, 'Погода сегодня')],
        )))
        client = AsyncMock()
        client.chat_json.side_effect = LLMResponseException()
        with patch('app.logic.question.LLMClient') as factory:
            factory.return_value.__aenter__.return_value = client
            result = await logic.similar('Как называется седьмая последовательность')
        self.assertEqual([q.question_id for q in result.questions], [1])
        self.assertEqual(result.questions[0].method, 'math')
        self.assertFalse(result.ai_used)
