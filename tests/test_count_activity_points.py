import unittest
import subprocess
import sys
from importlib.util import find_spec
from unittest.mock import patch

from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from scripts import count_activity_points


class StandaloneModelRegistrationTests(unittest.TestCase):
    def test_script_registers_models_in_fresh_process(self):
        subprocess.run(
            [sys.executable, '-c',
             'import scripts.count_activity_points; from sqlalchemy.orm import configure_mappers; configure_mappers()'],
            check=True, capture_output=True, text=True,
        )


@unittest.skipUnless(find_spec('aiosqlite'), 'aiosqlite is required')
class CountActivityPointsTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.engine = create_async_engine('sqlite+aiosqlite:///:memory:')
        self.addAsyncCleanup(self.engine.dispose)
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)
        self.patcher = patch.object(count_activity_points, 'async_session_maker', self.sessions)
        self.patcher.start()
        self.addCleanup(self.patcher.stop)
        async with self.engine.begin() as conn:
            await conn.execute(text('CREATE TABLE "UserMetricsDB" (user_id INTEGER, message_points INTEGER, answer_points INTEGER, question_author_points INTEGER)'))
            await conn.execute(text('CREATE TABLE "ItemSketchDB" (id INTEGER PRIMARY KEY, name TEXT, tag TEXT, hash TEXT, description TEXT, emodzi TEXT, custom_emodzi_id TEXT, data JSON, actions JSON, parameters JSON, created_at DATETIME, updated_at DATETIME)'))
            await conn.execute(text('INSERT INTO "ItemSketchDB" (id, name, tag, hash, data, actions, parameters) VALUES (1, :name, :tag, :hash, :data, :actions, :parameters)'), {'name': 'points', 'tag': 'activity_point', 'hash': 'points', 'data': '{"all_counts_all_time": 99}', 'actions': '{}', 'parameters': '{}'})

    async def test_preview_and_write_sum_all_metric_categories(self):
        async with self.engine.begin() as conn:
            await conn.execute(text('INSERT INTO "UserMetricsDB" VALUES (1, 10, 20, 3), (2, 4, 5, 6)'))
        self.assertEqual(await count_activity_points.count_points(), (48, 2, None))
        async with self.engine.connect() as conn:
            self.assertEqual(await conn.scalar(text('SELECT json_extract(data, :path) FROM "ItemSketchDB"'), {'path': '$.all_counts_all_time'}), 99)
        self.assertEqual(await count_activity_points.count_points(apply=True), (48, 2, 99))
        async with self.engine.connect() as conn:
            self.assertEqual(await conn.scalar(text('SELECT json_extract(data, :path) FROM "ItemSketchDB"'), {'path': '$.all_counts_all_time'}), 48)

    async def test_empty_metrics_do_not_replace_existing_total(self):
        with self.assertRaises(ValueError):
            await count_activity_points.count_points(apply=True)
        async with self.engine.connect() as conn:
            self.assertEqual(await conn.scalar(text('SELECT json_extract(data, :path) FROM "ItemSketchDB"'), {'path': '$.all_counts_all_time'}), 99)
