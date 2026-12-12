import asyncio
import os
import unittest
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import httpx
from alembic.config import Config
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.api.depends.session import run_transaction_callbacks
from app.db.base import Base
from app.db.dao.models import DAO
from app.db.models.achievement import AchievementWalletDB, UserAchievementDB
from app.db.models.item import ItemSketchDB
from app.db.models.main import DsUserDB, UserDB
from app.exception.account_link import AccountLinkAchievementDataError
from app.logging.achievement import MESSAGE_REWARD
from app.logging.base import botlog
from app.logic.account_link import AccountLinkLogic
from app.logic.achievement import AchievementLogic
from app.logic.achievement_catalog import ACHIEVEMENTS_BY_METRIC, ResourceReward
from app.redis.account_link import AccountLinkRequest
from app.service.achievement import AchievementService
from app.validate.api.achievement import AchievementShowcase
from app.redis.store import store
from config import settings
from run import app
from scripts import backfill_achievements


TEST_DSN = os.getenv('ACHIEVEMENT_TEST_DSN')


def create_schema_before_upgrade(connection):
    new_tables = {AchievementWalletDB.__table__, UserAchievementDB.__table__}
    tables = [table for table in Base.metadata.tables.values() if table not in new_tables]
    Base.metadata.create_all(connection, tables=tables)


def migrate(connection, direction):
    migration = ScriptDirectory.from_config(Config('alembic.ini')).get_revision('bb5d53d5c741').module
    with Operations.context(MigrationContext.configure(connection)):
        getattr(migration, direction)()


@unittest.skipUnless(TEST_DSN, 'Укажите ACHIEVEMENT_TEST_DSN для PostgreSQL')
class AchievementTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        schema = f'achievement_test_{uuid4().hex}'
        admin = create_async_engine(TEST_DSN)
        self.addAsyncCleanup(admin.dispose)
        async with admin.begin() as conn:
            await conn.execute(text(f'CREATE SCHEMA {schema}'))

        async def drop_schema():
            async with admin.begin() as conn:
                await conn.execute(text(f'DROP SCHEMA {schema} CASCADE'))

        self.addAsyncCleanup(drop_schema)
        engine = create_async_engine(TEST_DSN, connect_args={'server_settings': {'search_path': schema}})
        self.addAsyncCleanup(engine.dispose)
        self.engine = engine
        self.sessions = async_sessionmaker(engine, expire_on_commit=False)
        async with engine.begin() as conn:
            await conn.run_sync(create_schema_before_upgrade)
            await conn.run_sync(migrate, 'upgrade')
        async with self.sessions.begin() as session:
            user = UserDB(tg_id=1)
            session.add(user)
            await session.flush()
            self.user_id = user.id

    async def record_messages(self, count: int):
        async with self.sessions.begin() as session:
            logic = AchievementLogic(session)
            await logic.lock_user(self.user_id)
            await logic.record_reward(self.user_id, MESSAGE_REWARD, 0, message_count=count)

    async def state(self):
        async with self.sessions() as session:
            user = await DAO(session).user.query_by_user_id(self.user_id)
            codes = {row.achievement_code for row in user.achievements}
            wallet = await AchievementService(session).balance(self.user_id)
            return codes, (wallet.balance, wallet.total_earned, wallet.total_spent)

    async def test_migration_downgrade(self):
        async with self.engine.begin() as conn:
            await conn.run_sync(migrate, 'downgrade')
            lookup = text('SELECT to_regclass(:name)')
            for table in (AchievementWalletDB, UserAchievementDB):
                self.assertIsNone(await conn.scalar(lookup, {'name': f'"{table.__tablename__}"'}))
            self.assertIsNotNone(await conn.scalar(lookup, {'name': '"UserDB"'}))

    async def test_threshold(self):
        await self.record_messages(99)
        self.assertEqual(await self.state(), (set(), (0, 0, 0)))
        await self.record_messages(1)
        self.assertEqual(await self.state(), ({'messages_1'}, (5, 5, 0)))

    async def test_repeated_check(self):
        await self.record_messages(100)
        await self.record_messages(1)
        self.assertEqual(await self.state(), ({'messages_1'}, (5, 5, 0)))

    async def test_concurrent_award(self):
        # Race at the SQL boundary even without the normal user lock.
        first_inserted = asyncio.Event()
        second_started = asyncio.Event()

        async def first():
            async with self.sessions.begin() as session:
                awarded = await AchievementLogic(session).award(self.user_id, {'messages_1': 5})
                first_inserted.set()
                await second_started.wait()
            return awarded

        async def second():
            await first_inserted.wait()
            async with self.sessions.begin() as session:
                second_started.set()
                return await AchievementLogic(session).award(self.user_id, {'messages_1': 5})

        result = await asyncio.wait_for(asyncio.gather(first(), second()), timeout=10)
        self.assertEqual(result, [{'messages_1'}, set()])
        self.assertEqual(await self.state(), ({'messages_1'}, (5, 5, 0)))

    async def test_multiple_levels(self):
        await self.record_messages(10_000)
        self.assertEqual(await self.state(), ({'messages_1', 'messages_2', 'messages_3'}, (40, 40, 0)))

    async def test_backfill_is_idempotent(self):
        points = 1000
        rewards = [(datetime.now(UTC), MESSAGE_REWARD, points)]
        with (
            patch.object(backfill_achievements, 'async_session_maker', self.sessions),
            patch('app.db.decor.async_session_maker', self.sessions),
            patch.dict(settings.VALUES, {'activity_points_factor': 1}),
            patch('app.logic.achievement.read_historical_rewards', return_value=rewards) as read,
        ):
            self.assertEqual(await backfill_achievements.backfill(1, 0), 1)
            self.assertEqual(await backfill_achievements.backfill(1, 0), 1)
            read.assert_called_once()
        async with self.sessions() as session:
            metrics = await DAO(session).user_metrics.metrics(self.user_id)
            self.assertEqual(metrics.messages, 100)
            self.assertTrue(metrics.history_restored)
        self.assertEqual((await self.state())[1], (10, 10, 0))

    async def test_rollback(self):
        async with self.sessions() as session:
            logic = AchievementLogic(session)
            await logic.lock_user(self.user_id)
            await logic.record_reward(self.user_id, MESSAGE_REWARD, 0, message_count=100)
            self.assertEqual((await AchievementService(session).balance(self.user_id)).balance, 5)
            await session.rollback()
        self.assertEqual(await self.state(), (set(), (0, 0, 0)))

    async def test_cannot_overspend(self):
        await self.record_messages(100)
        async with self.sessions.begin() as session:
            logic = AchievementLogic(session)
            self.assertFalse(await logic.spend_points(self.user_id, 6))
            self.assertTrue(await logic.spend_points(self.user_id, 5))
            self.assertFalse(await logic.spend_points(self.user_id, 1))
        self.assertEqual(await self.state(), ({'messages_1'}, (0, 5, 5)))

    async def test_achievement_reads_use_one_query_per_endpoint(self):
        await self.record_messages(1000)
        statements = []

        def capture(conn, cursor, statement, params, context, executemany):
            statements.append(statement)

        engine = self.engine.sync_engine
        event.listen(engine, 'before_cursor_execute', capture)
        self.addCleanup(event.remove, engine, 'before_cursor_execute', capture)
        transport = httpx.ASGITransport(app=app)
        with patch('app.api.depends.session.async_session_maker', self.sessions):
            async with httpx.AsyncClient(
                transport=transport, base_url='http://test', headers={'user_id': str(self.user_id)},
            ) as client:
                for route in ('collection', 'balance', 'stats', 'messages_1'):
                    statements.clear()
                    response = await client.get(f'/achievements/{route}')
                    self.assertEqual(response.status_code, 200, response.text)
                    self.assertEqual(len(statements), 1, route)
                    self.assertIn('LEFT OUTER JOIN', statements[0])

    async def test_achievement_events_are_logged_after_commit(self):
        events = []
        handler = botlog.logger.add(
            lambda message: events.append(message.record),
            filter=lambda record: record['level'].name.startswith('ACHIEVEMENT '),
        )
        self.addCleanup(botlog.logger.remove, handler)
        rewards = [(datetime.now(UTC), MESSAGE_REWARD, 1000)]

        async with self.sessions() as session:
            logic = AchievementLogic(session)
            await logic.lock_user(self.user_id)
            await logic.record_reward(self.user_id, MESSAGE_REWARD, 0, message_count=100)
            await session.rollback()
        self.assertEqual(events, [])

        async with self.sessions() as session:
            logic = AchievementLogic(session)
            await logic.lock_user(self.user_id)
            metrics = await logic.dao.user_metrics.get_or_create(self.user_id)
            self.assertTrue(await logic.restore(metrics, rewards, 10))
            self.assertFalse(await logic.spend_points(self.user_id, 11))
            self.assertTrue(await logic.spend_points(self.user_id, 5))
            await logic.set_showcase(self.user_id, AchievementShowcase(codes=['messages_1']))
            self.assertEqual(events, [])
            await session.commit()
            await run_transaction_callbacks(session, 'after_commit')

        self.assertEqual([record['level'].name for record in events], [
            'ACHIEVEMENT RESTORE', 'ACHIEVEMENT AWARD', 'ACHIEVEMENT AWARD', 'ACHIEVEMENT SPEND',
            'ACHIEVEMENT SHOWCASE',
        ])
        self.assertTrue(all(record['extra']['user_id'] == self.user_id for record in events))

    async def test_showcase_api_rejects_unearned_and_reorders(self):
        await self.record_messages(1000)
        transport = httpx.ASGITransport(app=app)
        with patch('app.api.depends.session.async_session_maker', self.sessions):
            async with httpx.AsyncClient(
                transport=transport, base_url='http://test', headers={'user_id': str(self.user_id)},
            ) as client:
                self.assertEqual(len((await client.get('/achievements/catalog')).json()), 50)
                for codes in (['messages_1', 'messages_2'], ['messages_2', 'messages_1']):
                    response = await client.put('/achievements/showcase', json={'codes': codes})
                    self.assertEqual(response.status_code, 200, response.text)
                response = await client.put('/achievements/showcase', json={'codes': ['messages_3']})
                self.assertEqual(response.status_code, 409)
                collection = (await client.get('/achievements/collection')).json()
                for code in ('messages_1', 'messages_3', 'first_zero'):
                    response = await client.get(f'/achievements/{code}')
                    self.assertEqual(response.status_code, 200, response.text)
                    metric = next(item['metric'] for item in collection if item['code'] == code)
                    self.assertEqual(response.json(), [item for item in collection if item['metric'] == metric])
                self.assertEqual((await client.get('/achievements/unknown_code')).status_code, 404)
                self.assertEqual(collection[0]['showcase_position'], 2)
                self.assertEqual(collection[1]['showcase_position'], 1)
                self.assertEqual(collection[2]['current_value'], 1000)
                self.assertEqual((await client.get('/achievements/balance')).json()['balance'], 15)
                self.assertEqual((await client.get('/achievements/stats')).json()['earned'], 2)

    async def test_resource_reward_notifies_after_commit(self):
        async with self.sessions.begin() as session:
            sketch = ItemSketchDB(name='Очки активности', tag='activity_point', hash='activity_point')
            session.add(sketch)
            await session.flush()
            sketch_id = sketch.id
        entry = replace(ACHIEVEMENTS_BY_METRIC['messages'][0], resource_reward=ResourceReward('activity_point', 3))
        notify = AsyncMock()
        with (
            patch.dict(ACHIEVEMENTS_BY_METRIC, {'messages': (entry,)}),
            patch.object(store.message, 'save_item_notification', notify),
        ):
            async with self.sessions() as session:
                logic = AchievementLogic(session)
                await logic.lock_user(self.user_id)
                await logic.record_reward(self.user_id, MESSAGE_REWARD, 0, message_count=100)
                notify.assert_not_awaited()
                await session.commit()
                await run_transaction_callbacks(session, 'after_commit')
            await self.record_messages(1)
        notify.assert_awaited_once()
        async with self.sessions() as session:
            dao = DAO(session)
            metrics = await dao.user_metrics.metrics(self.user_id)
            self.assertEqual(metrics.message_points, 0)
            inventory = await dao.inventory.query_by_user_id(self.user_id)
            stacks = await dao.item.query_stacks(inventory.id, sketch_id)
            self.assertEqual(sum(item.quantity for item in stacks), 3)

    async def test_account_link_preserves_achievement_data(self):
        async with self.sessions.begin() as session:
            discord = DsUserDB(ds_id=2, username='test')
            discord_user = UserDB(ds_user=discord)
            session.add(discord_user)
            await session.flush()
            discord_owner_id = discord_user.id
            for user_id in (self.user_id, discord_owner_id):
                await AchievementLogic(session).award(user_id, {'messages_1': 5})
        for platform in ('telegram', 'discord'):
            request = AccountLinkRequest(
                request_id=uuid4(), telegram_user_id=self.user_id, telegram_id=1,
                discord_user_id=discord_owner_id, discord_id=2, former_telegram_id=None, former_discord_id=None,
                initiator_platform=platform, expires_at=datetime.now(UTC) + timedelta(minutes=5),
                code_digest='', status='pending',
            )
            async with self.sessions.begin() as session:
                with self.assertRaises(AccountLinkAchievementDataError):
                    await AccountLinkLogic(session).transfer(request)
        async with self.sessions() as session:
            for user_id in (self.user_id, discord_owner_id):
                user = await DAO(session).user.query_by_user_id(user_id)
                self.assertEqual(len(user.achievements), 1)
                self.assertEqual(user.achievement_wallet.balance, 5)
