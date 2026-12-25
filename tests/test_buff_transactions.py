import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.db.models.buff import BuffActionDB, BuffGrantDB
from app.logic.buff import BuffEngine
from app.logic.buff_catalog import BuffDefinition, CATALOG
from app.logic.buff_catalog.catalog import load_catalog
from app.logic.activity import ActivityLogic
from app.logic.item import ItemLogic
from app.validate.api.buff import BuffGrantInput, BuffPage
from app.validate.api.item import AnswerItemChange, QueryItemUse


class LocalSession:
    """Use real SQLAlchemy transactions on SQLite, without PostgreSQL-specific locks."""
    def __init__(self, session):
        self.session = session
        self.add = session.add
        self.user = SimpleNamespace(member=SimpleNamespace(organ_id=7), beyonder=None)

    async def get(self, model, key, **kwargs):
        if model is BuffGrantDB:
            return self.session.get(model, key, **kwargs)
        return self.user

    async def scalar(self, query):
        return self.session.scalar(query)

    async def scalars(self, query):
        return self.session.scalars(query)

    async def flush(self):
        self.session.flush()


@pytest.fixture
def engine(monkeypatch):
    database = create_engine('sqlite://')
    BuffGrantDB.__table__.create(database)
    BuffActionDB.__table__.create(database)
    monkeypatch.setitem(CATALOG, 'test', BuffDefinition(
        'test', 'Test', 'Description', 'buff', '+{value:g}', action='test_action', cap=10,
    ))
    with Session(database) as session:
        engine = BuffEngine(LocalSession(session))
        monkeypatch.setattr(engine.dao, 'lock', AsyncMock())
        yield engine
    database.dispose()


def test_catalog_answer_reward(engine, tmp_path, monkeypatch):
    path = tmp_path / 'metadata.json'
    effect = {
        'name': 'Память', 'description': 'Бонус к награде', 'kind': 'buff',
        'action': 'question_answer', 'magnitude': 20, 'scopes': ['personal'],
        'sequences': [9],
    }
    path.write_text(json.dumps({'effects': {'memory': effect}}), encoding='utf-8')
    monkeypatch.setitem(CATALOG, 'memory', load_catalog(path)['memory'])

    async def scenario():
        grant = await engine.grant(BuffGrantInput(
            definition='memory', scope='personal', target_id=1, source='test', uses=1,
        ))
        with pytest.raises(HTTPException):
            await engine.grant(BuffGrantInput(definition='memory', scope='global', source='test'))
        monkeypatch.setattr('app.logic.base.DAO', lambda session: SimpleNamespace(session=session))
        monkeypatch.setattr('app.db.dao.buff.BuffDAO.lock', AsyncMock())
        logic = ActivityLogic(engine.session, user_id=1)
        logic.get_user = AsyncMock(return_value=SimpleNamespace(id=1))
        logic._award_answer_points = AsyncMock(side_effect=lambda amount: (amount, amount))
        assert await logic.get_activity_points_question(1) == (100, 100)
        assert grant.remaining_uses == 1
        engine.session.user.beyonder = SimpleNamespace(seq_number=9, seq=True)
        assert await logic.get_activity_points_question(2) == (120, 120)
        assert await logic.get_activity_points_question(2) == (120, 120)
        assert grant.remaining_uses == 0
        assert logic._award_answer_points.await_count == 2
        assert await logic.get_activity_points_question(3) == (100, 100)

    asyncio.run(scenario())


def test_dynamic_scope_and_menu(engine):
    async def scenario():
        for scope, target in [('global', None), ('organization', 7), ('chat', 8), ('server', 9), ('personal', 1)]:
            await engine.grant(BuffGrantInput(definition='test', scope=scope, target_id=target, source=scope,
                                              magnitude=3))
        async def menu(chat_id=None, server_id=None):
            data = await engine.list_user(1, chat_id, server_id, False, 0, 5)
            return BuffPage.model_validate(data).items[0]

        assert (await menu()).bonus == '+9'
        assert (await menu(chat_id=8)).bonus == '+10'
        assert (await menu(server_id=9)).sources[-2].source == 'server'
        engine.session.user.member = None
        assert (await menu()).bonus == '+6'
        assert (await menu(chat_id=99)).bonus == '+6'
        with pytest.raises(HTTPException):
            await menu(8, 9)

    asyncio.run(scenario())


def test_retry_and_rollback(engine):
    async def scenario():
        session = engine.session.session
        grant = await engine.grant(BuffGrantInput(
            definition='test', scope='personal', target_id=1, source='item', uses=1,
        ))
        session.commit()
        callback = AsyncMock(return_value=({'reward': 5}, ['test']))
        await engine.apply_action(1, 'event', 'test_action', callback)
        assert grant.remaining_uses == 0
        session.rollback()
        assert grant.remaining_uses == 1
        assert session.scalar(select(BuffActionDB)) is None
        await engine.apply_action(1, 'event', 'test_action', callback)
        session.commit()
        assert await engine.apply_action(1, 'event', 'test_action', callback) == {'reward': 5}
        assert callback.await_count == 2
        assert not (await engine.list_user(1, None, None, False, 0, 5))['items']
        history = await engine.list_user(1, None, None, True, 0, 5)
        assert history['items'][0]['sources'][0]['status'] == 'exhausted'

    asyncio.run(scenario())


def test_buff_item_retry(engine, monkeypatch):
    async def scenario():
        monkeypatch.setattr('app.db.dao.buff.BuffDAO.lock', AsyncMock())
        item = SimpleNamespace(id=12, parameters={}, actions={'grant_buff': {'definition': 'test', 'uses': 3}})
        result = AnswerItemChange.model_validate({
            'user': {'user_id': 1, 'setting': {
                'get_notify': True, 'notify_platform': 'auto', 'use_ephemeral_message': False,
            }},
            'item': {'item_id': 12, 'name': 'Test', 'tag': 'item', 'hash': 'test', 'data': {}, 'actions': {}},
        })
        logic = SimpleNamespace(
            user_id=1, dao=SimpleNamespace(session=engine.session, item_sketch=SimpleNamespace(
                query_by_id=AsyncMock(return_value=item),
            )), parameters=ItemLogic.parameters, _consume_self=AsyncMock(return_value=result),
        )
        logic._use_buff = ItemLogic._use_buff.__get__(logic)
        query = QueryItemUse(item_id=12, stack_id=3)
        await ItemLogic.use(logic, query, 'item-request')
        engine.session.session.commit()
        assert await ItemLogic.use(logic, query, 'item-request') == result
        logic._consume_self.assert_awaited_once()
        with pytest.raises(HTTPException) as error:
            await ItemLogic.use(logic, query.model_copy(update={'quantity': 2}), 'item-request')
        assert error.value.status_code == 409

    asyncio.run(scenario())
