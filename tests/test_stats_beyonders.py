import unittest
from importlib.util import find_spec
from types import SimpleNamespace
from unittest.mock import AsyncMock

from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from app.db.base import Base
from app.db.models.beyonder import BeyonderDB, GreatAncientDB, PathDB, SequenceDB
from app.db.models.main import UserDB
from app.logic.stats import StatsLogic
from app.logic.beyonder import BeyonderLogic
from app.exception.base import PageDontFindError

from run import app


class SequenceBeyondersTest(unittest.IsolatedAsyncioTestCase):
    def test_parameter_validation(self):
        client = TestClient(app)
        for url in ('/stats/beyonders/-2', '/stats/beyonders/10', '/stats/beyonders/0?page=-1',
                    '/stats/beyonders/0?per_page=51'):
            self.assertEqual(client.get(url).status_code, 400)

    @unittest.skipUnless(find_spec('aiosqlite'), 'Для тестовой базы нужен aiosqlite')
    async def test_real_sqlite_filters_and_pages(self):
        engine = create_async_engine('sqlite+aiosqlite://')
        self.addAsyncCleanup(engine.dispose)
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        async with engine.begin() as conn:
            tables = [t for t in Base.metadata.sorted_tables if t.name != 'OrganEventDB']
            await conn.run_sync(Base.metadata.create_all, tables=tables)
        async with sessions.begin() as session:
            ga = GreatAncientDB(name='Ancient', group='Group')
            path = PathDB(ga=ga)
            zero = SequenceDB(path=path, number=0, name='God')
            nine = SequenceDB(path=path, number=9, name='Nine')
            session.add_all([
                UserDB(name='Zero', beyonder=BeyonderDB(seq=zero)),
                UserDB(name='Ancient no sequence', beyonder=BeyonderDB(ga=ga)),
                UserDB(name='Ancient with sequence', beyonder=BeyonderDB(seq=zero, ga=ga)),
                UserDB(name='Nine', beyonder=BeyonderDB(seq=nine)),
            ])
        async with sessions() as session:
            logic = StatsLogic(session)
            first = await logic.sequence_beyonders(-1, 0, 1)
            second = await logic.sequence_beyonders(-1, 1, 1)
            self.assertEqual((first.count, first.beyonders[0].user.name), (2, 'Ancient no sequence'))
            self.assertEqual((first.page.number, first.page.max, second.page.number), (0, 2, 1))
            self.assertEqual(first.beyonders[0].beyonder.seq, -1)
            self.assertEqual(first.beyonders[0].beyonder.seq_name, 'Ancient')
            self.assertIsNone(first.beyonders[0].beyonder.path_name)
            info = await BeyonderLogic(session, first.beyonders[0].user.user_id).info()
            self.assertEqual(info.beyonder.seq_name, 'Ancient')
            self.assertIsNone(info.points)
            self.assertEqual(second.beyonders[0].user.name, 'Ancient with sequence')
            zero_result = await logic.sequence_beyonders(0, 0, 5)
            nine_result = await logic.sequence_beyonders(9, 0, 5)
            self.assertEqual([x.user.name for x in zero_result.beyonders], ['Zero'])
            self.assertEqual([x.user.name for x in nine_result.beyonders], ['Nine'])
            self.assertEqual(zero_result.beyonders[0].beyonder.path_name, 'God')

    async def test_missing_page_and_openapi_responses(self):
        logic = object.__new__(StatsLogic)
        logic.dao = SimpleNamespace(user=SimpleNamespace(get_beyonders_by_sequence_paginated=AsyncMock(return_value=([], 0))))
        with self.assertRaises(PageDontFindError) as error:
            await logic.sequence_beyonders(0, 1, 5)
        self.assertEqual(error.exception.status_code, 475)
        responses = app.openapi()['paths']['/stats/beyonders/{sequence}']['get']['responses']
        self.assertIn('400', responses)
        self.assertIn('475', responses)
        self.assertNotIn('422', responses)
