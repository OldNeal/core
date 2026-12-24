import unittest
from importlib.util import find_spec
from types import SimpleNamespace
from unittest.mock import AsyncMock

from fastapi.testclient import TestClient
from sqlalchemy import literal, select, text, union_all
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db.dao.leaderboard import LeaderboardDAO
from app.logic.setting.user import UserSetting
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
    async def test_activity_points_sum_current_stacks_and_exclude_warehouses(self):
        engine = create_async_engine('sqlite+aiosqlite:///:memory:')
        self.addAsyncCleanup(engine.dispose)
        async with engine.begin() as connection:
            for statement in (
                'CREATE TABLE "InventoryDB" (id INTEGER PRIMARY KEY, user_id INTEGER)',
                'CREATE TABLE "ItemSketchDB" (id INTEGER PRIMARY KEY, tag TEXT)',
                'CREATE TABLE "ItemDB" (id INTEGER PRIMARY KEY, inventory_id INTEGER, sketch_id INTEGER, quantity INTEGER)',
                "INSERT INTO ItemSketchDB VALUES (1, 'activity_point'), (2, 'other')",
                'INSERT INTO "InventoryDB" VALUES (1, 10), (2, 20), (3, NULL)',
                'INSERT INTO "ItemDB" VALUES (1, 1, 1, 30), (2, 1, 1, 20), (3, 2, 1, 40), (4, 3, 1, 999), (5, 2, 2, 999)',
            ):
                await connection.execute(text(statement))
        async with async_sessionmaker(engine)() as session:
            dao = LeaderboardDAO(session)
            rows = await dao.ranked_rows(dao.activity_point_balances(), 20)
            self.assertEqual([(row.entity_id, row.score) for row in rows], [(10, 50), (20, 40)])
            self.assertEqual(next(row.gap for row in rows if row.is_viewer), 10)

    async def test_quiz_rating_queries_rank_players_and_visible_questions(self):
        engine = create_async_engine('sqlite+aiosqlite:///:memory:')
        self.addAsyncCleanup(engine.dispose)
        async with engine.begin() as connection:
            for statement in (
                'CREATE TABLE "PlayerDB" (id INTEGER PRIMARY KEY, user_id INTEGER)',
                'CREATE TABLE "EruditeDB" (id INTEGER PRIMARY KEY, player_id INTEGER, rating FLOAT)',
                'CREATE TABLE "QuestionDB" (id INTEGER PRIMARY KEY, rating FLOAT, is_hidden BOOLEAN, is_deleted BOOLEAN)',
                'INSERT INTO "PlayerDB" VALUES (1, 10), (2, 20)',
                'INSERT INTO "EruditeDB" VALUES (1, 1, 1100), (2, 2, 1250)',
                'INSERT INTO "QuestionDB" VALUES (1, 1050, 0, 0), (2, 1300, 0, 0), (3, 1500, 1, 0), (4, 1600, 0, 1)',
            ):
                await connection.execute(text(statement))
        async with async_sessionmaker(engine)() as session:
            dao = LeaderboardDAO(session)
            players = await dao.ranked_rows(dao.player_ratings(), 10)
            questions = await dao.ranked_rows(dao.hardest_questions(), None)
            self.assertEqual([(row.entity_id, row.score) for row in players], [(20, 1250), (10, 1100)])
            self.assertEqual(next(row.gap for row in players if row.is_viewer), 150)
            self.assertEqual([(row.entity_id, row.score) for row in questions], [(2, 1300), (1, 1050)])

    def test_hidden_top_is_visible_and_editable(self):
        setting = UserSetting({})
        self.assertFalse(setting.public_values['hidden_top'])
        setting.update({'hidden_top': True})
        self.assertTrue(setting.model_dump_db()['hidden_top'])
        setting.update({'hidden_top': False})
        self.assertFalse(setting.public_values['hidden_top'])

    async def test_hidden_scores_remain_in_ranks_gap_and_personal_result(self):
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
            rows = await dao.ranked_rows(scores, 3)
            self.assertEqual([(row.entity_id, row.rank) for row in rows], [(1, 1), (2, 2), (3, 3), (4, 4)])
            self.assertEqual(next(row.gap for row in rows if row.is_viewer), 20)

            rows = await dao.ranked_rows(scores, 2)
            self.assertEqual(next(row.entity_id for row in rows if row.is_viewer), 2)

    async def test_hidden_name_is_anonymized(self):
        users = [
            SimpleNamespace(id=1, _setting={'hidden_top': True}, name='Hidden'),
            SimpleNamespace(id=2, _setting={'hidden_top': False}, name='Visible'),
            SimpleNamespace(id=3, _setting=None, name='Default'),
        ]
        dao = LeaderboardDAO(SimpleNamespace(scalars=AsyncMock(return_value=users)))
        self.assertEqual(await dao.names('messages', [1, 2, 3]), {1: '???', 2: 'Visible', 3: 'Default'})
