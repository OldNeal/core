import unittest
from datetime import UTC, datetime, timedelta
from importlib.util import find_spec
from unittest.mock import AsyncMock, patch

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db.base import Base
from app.db.models.beyonder import AdvancementDB, BeyonderDB, GreatAncientDB, PathDB, SequenceDB
from app.db.models.item import InventoryDB, ItemDB, ItemSketchDB
from app.db.models.main import UserDB
from app.exception.beyonder import HaveActivityPointsError
from app.logic.beyonder import BeyonderLogic
from app.service.beyonder_madness import process_madness_day


@unittest.skipUnless(find_spec('aiosqlite'), 'Для тестовой базы нужен aiosqlite')
class MadnessTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        engine = create_async_engine('sqlite+aiosqlite://')
        self.addAsyncCleanup(engine.dispose)
        self.sessions = async_sessionmaker(engine, expire_on_commit=False)
        async with engine.begin() as conn:
            tables = [t for t in Base.metadata.sorted_tables if t.name != 'OrganEventDB']
            await conn.run_sync(Base.metadata.create_all, tables=tables)
        for target in (
            'app.db.dao.achievement.AchievementDAO.lock_history_awards',
            'app.logic.achievement_history.HistoryAchievementLogic.award_personal',
        ):
            mock = patch(target, new_callable=AsyncMock)
            mock.start()
            self.addCleanup(mock.stop)
        self.start = datetime.now(UTC).replace(microsecond=0)
        async with self.sessions.begin() as session:
            ga = GreatAncientDB(name='ВД', group='А')
            other = GreatAncientDB(name='Другой ВД', group='Б')
            for name, ancient in [('А', ga), ('Б', ga), ('В', other)]:
                path = PathDB(ga=ancient)
                session.add_all(SequenceDB(path=path, number=n, name=f'{name}{n}') for n in range(10))
            await session.flush()

    async def player(self, rank, points, *, bonus=0):
        async with self.sessions.begin() as session:
            seq = await session.scalar(select(SequenceDB).where(SequenceDB.name == f'А{max(rank, 0)}'))
            user = UserDB(name='Игрок', madness_points=points, madness_bonus=bonus)
            user.beyonder = BeyonderDB(seq=seq, ga=seq.path.ga if rank == -1 else None)
            session.add(user)
            await session.flush()
            return user.id

    async def advance(self, days):
        now = self.start + timedelta(days=days)
        with patch('app.db.decor.async_session_maker', self.sessions):
            while await process_madness_day(now):
                pass

    async def test_catch_up_and_mortal(self):
        user_id = await self.player(9, 2097)
        await self.advance(0)
        await self.advance(2)
        async with self.sessions() as session:
            info = await BeyonderLogic(session, user_id).info()
            self.assertEqual((info.beyonder.seq, info.madness.points), (9, 2099))
        await self.advance(5)
        await self.advance(5)
        async with self.sessions.begin() as session:
            logic = BeyonderLogic(session, user_id)
            info = await logic.info()
            self.assertIsNone(info.beyonder)
            self.assertEqual(info.madness.points, 2040)
            history = await logic.advancement_history(0, 5)
            self.assertEqual(history.total, 1)
            self.assertEqual(history.entries[0].operation, 'down')
            await logic.drink('А0')
            self.assertEqual((await logic.info()).madness.points, 2040)
            await logic.kill()
            self.assertEqual((await logic.info()).madness.points, 0)

    async def test_ancient_and_occupied_zero(self):
        user_id = await self.player(-1, 540)
        await self.advance(0)
        await self.advance(3)
        async with self.sessions() as session:
            info = await BeyonderLogic(session, user_id).info()
            self.assertEqual((info.beyonder.seq, info.madness.points), (0, 600))
        other = await self.player(-1, 540)
        await self.advance(6)
        async with self.sessions() as session:
            info = await BeyonderLogic(session, other).info()
            self.assertEqual((info.beyonder.seq, info.madness.points), (1, 600))

    async def test_switch_and_rollback(self):
        user_id = await self.player(6, 0)
        await self.advance(0)
        async with self.sessions.begin() as session:
            logic = BeyonderLogic(session, user_id)
            await logic.upseq(path_name='Б0')
            info = await logic.info()
            self.assertEqual((info.madness.points, info.madness.daily_bonus), (15, 1))
            await BeyonderLogic(session, user_id, is_admin=True).upseq(path_name='В0')
            info = await logic.info()
            self.assertEqual((info.madness.points, info.madness.daily_bonus), (3015, 251))
        await self.advance(3)
        async with self.sessions() as session:
            info = await BeyonderLogic(session, user_id).info()
            self.assertEqual((info.beyonder.path_name, info.beyonder.seq), ('Б0', 5))
            self.assertEqual((info.madness.points, info.madness.daily_bonus), (3771, 0))
        await self.advance(6)
        async with self.sessions() as session:
            info = await BeyonderLogic(session, user_id).info()
            self.assertEqual((info.beyonder.path_name, info.beyonder.seq), ('Б0', 6))

    async def test_protection_and_no_automatic_loss_of_control(self):
        user_id = await self.player(5, 5000)
        await self.advance(0)
        async with self.sessions.begin() as session:
            user = await session.get(UserDB, user_id)
            user.madness_protected_until = self.start + timedelta(days=3, hours=1)
        await self.advance(3)
        async with self.sessions() as session:
            info = await BeyonderLogic(session, user_id).info()
            self.assertEqual((info.beyonder.seq, info.madness.points), (5, 5003))
        await self.advance(6)
        async with self.sessions() as session:
            info = await BeyonderLogic(session, user_id).info()
            self.assertEqual((info.beyonder.seq, info.madness.points), (6, 5006))

    async def test_notifications_follow_crossings_and_commit(self):
        user_id = await self.player(9, 1679)
        async with self.sessions.begin() as session:
            user = await session.get(UserDB, user_id)
            user.tg_id = 123
        await self.advance(0)
        with patch('app.redis.message.MessageStore.save_madness_notification', new_callable=AsyncMock) as send:
            await self.advance(1)
            self.assertEqual([call.args[0] for call in send.await_args_list], ['warning'])
            self.assertEqual(send.await_args.args[4:7], (user_id, 1680, 2100))
            await self.advance(2)
            self.assertEqual(send.await_count, 1)
        async with self.sessions.begin() as session:
            user = await session.get(UserDB, user_id)
            user.madness_points = 2099
        with patch('app.redis.message.MessageStore.save_madness_notification', new_callable=AsyncMock) as send:
            await self.advance(3)
            self.assertEqual([call.args[0] for call in send.await_args_list], ['threshold', 'loss'])
            self.assertEqual(send.await_args.args[-1], 'Смертный')

    async def test_promotion_notifications_are_deferred(self):
        user_id = await self.player(6, 0)
        async with self.sessions() as session:
            logic = BeyonderLogic(session, user_id, is_admin=True)
            with patch('app.redis.message.MessageStore.save_madness_notification', new_callable=AsyncMock) as send:
                await logic.upseq(path_name='В0')
                self.assertEqual(send.await_count, 0)
                callbacks = session.info['after_commit']
                self.assertEqual([callback.args[0] for callback in callbacks], ['warning', 'threshold'])
                await session.rollback()
                self.assertEqual(send.await_count, 0)

    async def test_protection_expiration_notifies_once(self):
        user_id = await self.player(5, 100)
        await self.advance(0)
        async with self.sessions.begin() as session:
            user = await session.get(UserDB, user_id)
            user.madness_protected_until = self.start + timedelta(days=1)
        with patch('app.redis.message.MessageStore.save_madness_notification', new_callable=AsyncMock) as send:
            await self.advance(2)
            self.assertEqual([call.args[0] for call in send.await_args_list], ['protection_end'])

    async def test_meditation_caps_cost_and_preserves_inventory_on_failure(self):
        async with self.sessions.begin() as session:
            sketch = ItemSketchDB(name='Очки активности', tag='activity_point', hash='points')
            inventory = InventoryDB(items=[ItemDB(sketch=sketch, quantity=n) for n in (100, 250)])
            user = UserDB(name='Игрок', madness_points=4, inventory=inventory)
            session.add(user)
            await session.flush()
            user_id = user.id
        async with self.sessions.begin() as session:
            logic = BeyonderLogic(session, user_id)
            self.assertEqual((await logic.info()).activity_points, 350)
            with self.assertRaises(HaveActivityPointsError):
                await logic.meditate(4)
            user = await logic.get_user()
            self.assertEqual(user.madness_points, 4)
            items = await user.inventory.awaitable_attrs.items
            items[0].quantity += 100
            await logic.meditate(1)
        async with self.sessions.begin() as session:
            result = await BeyonderLogic(session, user_id).meditate(10)
            self.assertEqual((result.removed, result.spent, result.activity_points), (3, 300, 50))
            self.assertEqual(result.madness.points, 0)
