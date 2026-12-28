import asyncio
from datetime import date
from importlib.util import find_spec
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.constants import ORGAN_POINTS_TAG
from app.db.base import Base
from app.db.models.item import ItemSketchDB
from app.db.models.main import UserDB
from app.db.models.organ import MemberDB, OrganDB, OrganQuestWeekDB, WarehouseDB
from app.exception.organ import OrganPermissioError
from app.exception.setting import ParametrValidateError
from app.logic import organ_quest
from app.logic.item import ItemLogic
from app.logic.organ import WarehouseLogic
from app.logic.organ_quest import OrganQuestLogic
from app.logic.setting.organ import OrganSetting
from app.service import scheduler
from app.validate.api.organ import WarehouseTransfer


@pytest.mark.parametrize('invalid', [True, 0, -1, '12', 1.5])
def test_invalid_reward_warehouse(invalid):
    with pytest.raises(ParametrValidateError):
        OrganSetting().update({'quest_warehouse_id': invalid})


@pytest.mark.skipif(not find_spec('aiosqlite'), reason='Для тестовой базы нужен aiosqlite')
def test_weekly_quests(monkeypatch):
    async def scenario():
        engine = create_async_engine('sqlite+aiosqlite://')
        async with engine.begin() as connection:
            tables = [table for table in Base.metadata.sorted_tables if table.name != 'OrganEventDB']
            await connection.run_sync(Base.metadata.create_all, tables=tables)
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        async with sessions() as session:
            session.add_all([
                UserDB(id=1, name='Глава'),
                UserDB(id=2, name='Участник'),
                ItemSketchDB(id=1, tag=ORGAN_POINTS_TAG, name='Очки организации', hash='test-organ-point'),
                OrganDB(id=1, name='Первая', setting={'quest_warehouse_id': 2}),
                OrganDB(id=2, name='Вторая'),
                WarehouseDB(id=1, name='Общий', organ_id=1),
                WarehouseDB(id=2, name='Награды', organ_id=1),
                MemberDB(user_id=6, organ_id=2),
                MemberDB(user_id=1, organ_id=1, rank=0),
                *(MemberDB(user_id=user_id, organ_id=1) for user_id in range(2, 6)),
            ])
            await session.commit()
            logic = OrganQuestLogic(session, user_id=1)
            monkeypatch.setattr(organ_quest, 'current_week', lambda: date(2026, 12, 21))
            monkeypatch.setattr(organ_quest, 'choice', lambda quests: next(q for q in quests if q.code == 'activity_5000'))
            monkeypatch.setattr(scheduler, 'current_week', organ_quest.current_week)
            monkeypatch.setattr('app.db.decor.async_session_maker', sessions)
            await scheduler.prepare_organ_quest()
            monkeypatch.setattr(organ_quest, 'choice', lambda quests: quests[0])
            await scheduler.prepare_organ_quest()
            await logic.record({1: 10_001, 6: 5_000}, correct_user_id=1)
            await session.commit()
            warehouses = WarehouseLogic(session, user_id=1)
            assert (await logic.info()).reward_item.tag == ORGAN_POINTS_TAG
            assert (await warehouses.contents(2, 0, 10)).items[0].quantity == 20
            assert (await warehouses.contents(1, 0, 10)).items == []
            other = WarehouseLogic(session, user_id=6)
            other_id = (await OrganQuestLogic(session, user_id=6).info()).warehouse_id
            assert (await other.contents(other_id, 0, 10)).items[0].quantity == 10
            organ = await session.get(OrganDB, 1)
            organ.setting = {}
            await logic.record({1: 4_999})
            await session.commit()
            assert (await warehouses.contents(1, 0, 10)).items[0].quantity == 10
            assert (await warehouses.contents(2, 0, 10)).items[0].quantity == 20
            monkeypatch.setattr(organ_quest, 'current_week', lambda: date(2026, 12, 28))
            monkeypatch.setattr(organ_quest, 'choice', lambda quests: next(q for q in quests if q.code == 'team_5_5'))
            for user_id in range(1, 6):
                for _ in range(12 if user_id == 1 else 10):
                    await logic.record({user_id: 0, 6: 100}, correct_user_id=user_id)
            await session.commit()
            result = await logic.info()
            assert (result.completions, result.progress, result.points) == (2, 2, 10)
            assert result.contributions[1] == 2
            assert (await warehouses.contents(1, 0, 10)).items[0].quantity == 20
            await warehouses.transfer(WarehouseTransfer(item_id=1, source_warehouse_id=2, target_warehouse_id=1))
            with pytest.raises(OrganPermissioError):
                await WarehouseLogic(session, user_id=2).transfer(WarehouseTransfer(item_id=1, source_warehouse_id=1))
            withdrawn = await warehouses.transfer(WarehouseTransfer(item_id=1, source_warehouse_id=1, quantity=3))
            assert withdrawn.target_quantity == 3
            assert (await warehouses.contents(1, 0, 10)).items[0].quantity == 18
            monkeypatch.setattr(warehouses.store.message, 'save_item_transfer_notification', AsyncMock())
            sent = await ItemLogic(session, user_id=1, purpose_user_id=2).transfer(1, 3)
            assert sent.item.quantity == 3
            await ItemLogic(session, user_id=2, purpose_user_id=1).transfer(1, 3)
            await warehouses.transfer(WarehouseTransfer(item_id=1, target_warehouse_id=1, quantity=3))
            assert (await warehouses.contents(1, 0, 10)).items[0].quantity == 21
            assert (await logic.info()).points == 10
            await session.commit()
            assert (await logic.ranking(0, 0, 10)).count == 1
            previous = await logic.ranking(1, 0, 10)
            assert [row.points for row in previous.results] == [30, 10]
            await logic.record({1: 100}, correct_user_id=1)
            await session.rollback()
            assert (await logic.info()).progress == 2
            assert len((await session.scalars(select(OrganQuestWeekDB))).all()) == 2
            monkeypatch.setattr(organ_quest, 'current_week', lambda: date(2027, 1, 4))
            monkeypatch.setattr(organ_quest, 'choice', lambda quests: next(q for q in quests if q.code == 'answers_5'))
            await logic.record({1: 100}, correct_user_id=1)
            await session.delete(await logic.dao.member.query_by_user_id(1))
            await logic.record({1: 100}, correct_user_id=1)
            await logic.record({2: 100}, correct_user_id=2)
            await logic.record({6: 100}, correct_user_id=6)
            await session.commit()
            ranking = await logic.ranking(0, 0, 10)
            assert [(row.organ_id, row.progress) for row in ranking.results] == [(1, 2), (2, 1)]
            for _ in range(3):
                await logic.record({2: 100}, correct_user_id=2)
            await session.commit()
            assert (await logic.ranking(0, 0, 10)).results[0].points == 1
            assert (await WarehouseLogic(session, user_id=2).contents(1, 0, 10)).items[0].quantity == 22
        await engine.dispose()

    asyncio.run(scenario())
