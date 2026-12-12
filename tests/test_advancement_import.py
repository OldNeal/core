import os
import unittest
from datetime import UTC, datetime, timedelta
from unittest.mock import patch
from uuid import uuid4

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db.base import Base
from app.db.models.achievement import UserAchievementDB
from app.db.models.beyonder import AdvancementDB, BeyonderDB, GreatAncientDB, PathDB, SequenceDB
from app.db.models.item import ItemSketchDB
from app.db.models.main import UserDB
from app.logic.seq import sequences
from scripts import award_history_achievements, import_histories


@unittest.skipUnless(os.getenv('ACHIEVEMENT_TEST_DSN'), 'Требуется тестовый PostgreSQL')
class AdvancementImportTests(unittest.IsolatedAsyncioTestCase):
    async def test_old_path_dates_and_repeat_import(self):
        dsn = os.environ['ACHIEVEMENT_TEST_DSN']
        schema = f'advancement_test_{uuid4().hex}'
        admin = create_async_engine(dsn)
        self.addAsyncCleanup(admin.dispose)
        async with admin.begin() as conn:
            await conn.execute(text(f'CREATE SCHEMA {schema}'))

        async def drop_schema():
            async with admin.begin() as conn:
                await conn.execute(text(f'DROP SCHEMA {schema} CASCADE'))

        self.addAsyncCleanup(drop_schema)
        engine = create_async_engine(dsn, connect_args={'server_settings': {'search_path': schema}})
        self.addAsyncCleanup(engine.dispose)
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        transition = datetime(2026, 11, 1, tzinfo=UTC)
        async with sessions.begin() as session:
            ancient = GreatAncientDB(name='ВД', group='Группа')
            old_path, new_path = PathDB(ga=ancient), PathDB(ga=ancient)
            old = {rank: SequenceDB(name=f'А{rank}', number=rank, path=old_path) for rank in range(10)}
            new_zero = SequenceDB(name='Б0', number=0, path=new_path)
            player, other = UserDB(advancement_restored=True), UserDB(advancement_restored=True)
            session.add_all([*old.values(), new_zero, player, other,
                ItemSketchDB(name='Очки достижений', tag='achievement_point', hash='test')])
            await session.flush()
            session.add_all([
                BeyonderDB(user_id=player.id, seq_id=new_zero.id, ga_id=ancient.id,
                           last_upseq=datetime(2026, 11, 1, 3)),
                AdvancementDB(user_id=player.id, old_seq_id=old[0].id, new_seq_id=new_zero.id,
                              new_ga_id=ancient.id, occurred_at=transition, operation='up',
                              is_admin=False, manual=False),
                AdvancementDB(user_id=other.id, old_seq_id=new_zero.id, new_seq_id=new_zero.id,
                              new_ga_id=ancient.id, occurred_at=transition + timedelta(days=1),
                              operation='up', is_admin=False, manual=False),
            ])

        async def history():
            async with sessions() as session:
                statement = select(AdvancementDB.id, AdvancementDB.new_seq_id, AdvancementDB.occurred_at).where(
                    AdvancementDB.user_id == player.id,
                ).order_by(AdvancementDB.id)
                return (await session.execute(statement)).all()

        with patch.object(import_histories, 'async_session_maker', sessions):
            await import_histories.main()
            first = await history()
            await import_histories.main()
            self.assertEqual(await history(), first)

        self.assertEqual(len(first), 11)
        dates = {stage_id: occurred_at for _, stage_id, occurred_at in first}
        expected = transition - timedelta(days=60)
        for rank, stage in old.items():
            if rank:
                expected -= timedelta(days=sequences[rank].days)
            self.assertEqual(dates[stage.id], expected, f'С{rank}')

        with patch.object(award_history_achievements, 'async_session_maker', sessions):
            await award_history_achievements.main()
        async with sessions() as session:
            awards = set((await session.execute(select(
                UserAchievementDB.user_id, UserAchievementDB.achievement_code,
            ))).all())
        self.assertIn((player.id, f'world_first_zero_{old_path.id}'), awards)
        self.assertNotIn((player.id, f'world_first_zero_{new_path.id}'), awards)
        self.assertIn((other.id, 'first_zero'), awards)
        self.assertIn((other.id, f'world_first_zero_{new_path.id}'), awards)
