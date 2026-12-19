import unittest
from importlib.util import find_spec

from fastapi.testclient import TestClient
from sqlalchemy import literal, select, text, union_all
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db.dao.leaderboard import LeaderboardDAO
from run import app


class LeaderboardContractTest(unittest.TestCase):
    def test_invalid_kind_uses_documented_error(self):
        response = TestClient(app).get('/stats/leaderboards/unsupported')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['status_code'], 400)
        responses = app.openapi()['paths']['/stats/leaderboards/{kind}']['get']['responses']
        self.assertEqual(
            responses['400']['content']['application/json']['schema']['$ref'],
            '#/components/schemas/BaseExceptionResponse',
        )
        self.assertNotIn('422', responses)


@unittest.skipUnless(find_spec('aiosqlite'), 'aiosqlite is required')
class LeaderboardPrivacyTest(unittest.IsolatedAsyncioTestCase):
    async def test_hidden_scores_do_not_affect_ranks_gap_or_personal_result(self):
        engine = create_async_engine('sqlite+aiosqlite:///:memory:')
        self.addAsyncCleanup(engine.dispose)
        async with engine.begin() as connection:
            await connection.execute(text('CREATE TABLE "UserDB" (id INTEGER PRIMARY KEY, setting JSON)'))
            await connection.execute(
                text('INSERT INTO "UserDB" (id, setting) VALUES (:id, :setting)'),
                [
                    {'id': 1, 'setting': '{}'},
                    {'id': 2, 'setting': '{"hidden_top": true}'},
                    {'id': 3, 'setting': '{"hidden_top": false}'},
                    {'id': 4, 'setting': None},
                ],
            )

        candidates = union_all(*[
            select(literal(user_id).label('entity_id'), literal(score).label('score'))
            for user_id, score in [(1, 50), (2, 40), (3, 20), (4, 10)]
        ]).subquery()
        scores = select(candidates)
        async with async_sessionmaker(engine)() as session:
            dao = LeaderboardDAO(session)
            rows = await dao.ranked_rows(scores, 3, user_scores=True)
            self.assertEqual([(row.entity_id, row.rank) for row in rows], [(1, 1), (3, 2), (4, 3)])
            self.assertEqual(next(row.gap for row in rows if row.is_viewer), 30)

            rows = await dao.ranked_rows(scores, 2, user_scores=True)
            self.assertTrue(all(not row.is_viewer for row in rows))
