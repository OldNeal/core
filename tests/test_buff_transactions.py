import asyncio
import json
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.db.models.buff import BuffActionDB, BuffGrantDB
from app.db.models.item import ItemDB
from app.logic.buff import BuffEngine, now
from app.validate.api.base import AnswerUserBody
from app.logic.buff_catalog import BuffDefinition, CATALOG
from app.logic.buff_catalog.catalog import load_catalog
from app.logic.activity import ActivityLogic
from app.logic.item import ItemLogic
from app.exception.item import ItemUseUnavailableException
from app.service.buff import BuffService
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
    monkeypatch.setattr('app.logic.buff.now', lambda: datetime(2026, 12, 1, tzinfo=timezone.utc))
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


def test_item_modes_and_cooldown_per_instance(engine, monkeypatch):
    async def scenario():
        monkeypatch.setattr(BuffEngine, '__init__', lambda self, session: vars(self).update(vars(engine)))
        clock = [1000]
        monkeypatch.setattr('app.logic.item.now', lambda: SimpleNamespace(timestamp=lambda: clock[0]))
        sketch = SimpleNamespace(
            id=12, name='Test', tag='test', hash='test', data={}, description=None,
            emodzi=None, custom_emodzi_id=None,
            parameters={'stackable': False, 'consumable': False, 'cooldown_seconds': 60},
            actions={
                'first': {'handler': 'set_mode', 'definition': 'test', 'magnitude': 1},
                'second': {'handler': 'set_mode', 'definition': 'test', 'magnitude': 2},
                'off': {'handler': 'disable_mode'},
            },
        )
        stacks = [SimpleNamespace(id=i, quantity=1, data={}, inventory_id=1, sketch_id=12) for i in (3, 4)]
        logic = ItemLogic.__new__(ItemLogic)
        logic.user_id = logic.purpose_user_id = 1
        logic.dao = SimpleNamespace(
            session=engine.session, flush=engine.session.flush,
            item_sketch=SimpleNamespace(query_by_id=AsyncMock(return_value=sketch)),
            user=SimpleNamespace(lock_inventories=AsyncMock(return_value=True)),
        )
        logic.get_user = AsyncMock(return_value=SimpleNamespace(inventory=object()))
        logic._item_stacks = AsyncMock(return_value=stacks)
        logic.return_query_body = lambda user: AnswerUserBody.model_construct(user_id=1)

        async def use(code, stack_id=3):
            return await logic.use(QueryItemUse(item_id=12, stack_id=stack_id, action=code))

        await use('first')
        await use('first', 4)
        await use('second')
        active = await engine.dao.personal_grants(1, now())
        assert {row.source: row.magnitude for row in active} == {'item-mode:3': 2, 'item-mode:4': 1}
        await use('off')
        with pytest.raises(ItemUseUnavailableException):
            await use('first')
        await use('second', 4)
        clock[0] += 60
        await use('first')
        await use('off', 4)
        assert stacks[0].quantity == stacks[1].quantity == 1
        assert stacks[0].data['_item_state']['mode'] == 'first'
        ItemDB.__table__.create(engine.session.session.get_bind())
        engine.session.delete = AsyncMock()
        received = []
        logic._item_stacks.side_effect = [stacks, received]
        await logic.move_stacks(SimpleNamespace(id=1), SimpleNamespace(id=2), 12, 1)
        assert received[0].data['_item_state'] == {'ready_at': clock[0] + 60}
        assert not await engine.dao.personal_grants(1, now())

    asyncio.run(scenario())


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


def test_buff_detail_respects_context_and_history(engine):
    async def scenario():
        service = BuffService(engine.session, 1)
        grant = await engine.grant(BuffGrantInput(
            definition='test', scope='chat', target_id=8, source='chat', magnitude=3,
        ))
        with pytest.raises(HTTPException) as missing:
            await service.get_user_buff('test', None, None, False)
        assert missing.value.status_code == 404
        detail = await service.get_user_buff('test', 8, None, False)
        assert detail['bonus'] == '+3'
        assert detail['sources'][0]['source'] == 'chat'
        await engine.revoke(grant.id)
        with pytest.raises(HTTPException):
            await service.get_user_buff('test', 8, None, False)
        detail = await service.get_user_buff('test', 8, None, True)
        assert detail['sources'][0]['status'] == 'revoked'
        with pytest.raises(HTTPException) as unknown:
            await service.get_user_buff('unknown', 8, None, True)
        assert unknown.value.status_code == 404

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


def test_activity_limit_effects_and_uses(engine):
    async def scenario():
        await engine.grant(BuffGrantInput(definition='activity_limit_boost', scope='personal', target_id=1, source='boost'))
        await engine.grant(BuffGrantInput(definition='activity_limit_penalty', scope='personal', target_id=1, source='penalty', magnitude=500))
        assert await engine.activity_limit(1, 1200) == 1000
        assert await engine.activity_limit(1, 100) == 0
        with pytest.raises(HTTPException) as error:
            BuffEngine.validate_definition(BuffGrantInput(
                definition='activity_limit_boost', scope='personal', target_id=1, source='limited', uses=1,
            ))
        assert error.value.status_code == 422

    asyncio.run(scenario())


def test_activity_reward_preview_respects_effects_without_consuming_uses(engine):
    async def scenario():
        grant = await engine.grant(BuffGrantInput(
            definition='message_reward', scope='personal', target_id=1, source='buff', uses=1,
        ))
        await engine.grant(BuffGrantInput(
            definition='message_penalty', scope='personal', target_id=1, source='penalty', magnitude=3,
        ))
        assert await engine.activity_amount(1, 'activity_message', 10) == 12
        assert await engine.activity_amount(1, 'activity_voice', 5) == 5
        assert grant.remaining_uses == 1
        assert await engine.activity_amount(1, 'activity_message', 0) == 2
        grant.remaining_uses = 0
        await engine.session.flush()
        assert await engine.activity_amount(1, 'activity_message', 1) == 0

    asyncio.run(scenario())


def test_seer_seal_charges_accumulate_without_multiplying_reward(engine):
    async def scenario():
        seal = BuffGrantInput(definition='seer_seal', scope='personal', target_id=1,
                              source='item:12', magnitude=15, uses=1)
        await engine.grant(seal, quantity=2)
        await engine.grant(seal)

        async def answer(effects):
            return effects.get('seer_seal', 0), effects.keys()

        for expected in (15, 15, 15, 0):
            result = await engine._apply(1, 'question_answer', answer, None, None, None)
            assert result == expected

    asyncio.run(scenario())


def test_answer_buff_and_debuff(engine, monkeypatch):
    async def scenario():
        await engine.grant(BuffGrantInput(definition='answer_reward', scope='personal', target_id=1, source='buff', uses=1))
        await engine.grant(BuffGrantInput(definition='answer_penalty', scope='personal', target_id=1, source='debuff', magnitude=5, uses=1))
        monkeypatch.setattr('app.logic.base.DAO', lambda session: SimpleNamespace(session=session))
        monkeypatch.setattr('app.db.dao.buff.BuffDAO.lock', AsyncMock())
        logic = ActivityLogic(engine.session, user_id=1)
        logic.get_user = AsyncMock(return_value=SimpleNamespace(id=1))
        logic._award_answer_points = AsyncMock(side_effect=lambda amount: (amount, amount))
        assert await logic.get_activity_points_question(10) == (115, 115)
        assert await logic.get_activity_points_question(10) == (115, 115)
        assert await logic.get_activity_points_question(11) == (100, 100)

    asyncio.run(scenario())
