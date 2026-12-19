import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.endpoints.stats import stats_router
from app.logic.stats import StatsLogic
from app.validate.api.stats import AnswerGlobalMetrics


METRICS = {
    'messages': 10, 'message_points': 20, 'answer_points': 3,
    'question_author_points': 2, 'total_points': 25, 'questions_created': 4,
    'answers_total': 7, 'answers_correct': 5, 'answers_incorrect': 2,
    'longest_answer_streak': 3, 'longest_activity_streak': 6,
    'achievement_points_earned': 12,
}


class GlobalMetricsTests(unittest.IsolatedAsyncioTestCase):
    async def test_logic_returns_typed_dao_result(self):
        logic = StatsLogic.__new__(StatsLogic)
        logic.dao = SimpleNamespace(user_metrics=SimpleNamespace(global_stats=AsyncMock(return_value=METRICS)))
        result = await logic.global_metrics()
        self.assertEqual(result.model_dump(), METRICS)
        logic.dao.user_metrics.global_stats.assert_awaited_once()

    async def test_route_returns_metrics(self):
        app = FastAPI()
        app.include_router(stats_router)
        dependency = next(route for route in stats_router.routes if route.path == '/stats/metrics').dependant.dependencies[0].call

        async def session():
            yield object()

        app.dependency_overrides[dependency] = session
        with patch('app.api.endpoints.stats.StatsService') as service:
            service.return_value.global_metrics = AsyncMock(return_value=AnswerGlobalMetrics(**METRICS))
            with TestClient(app) as client:
                response = client.get('/stats/metrics')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), METRICS)
