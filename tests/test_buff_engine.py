from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import pytest
from pydantic import ValidationError
from app.logic.buff import BuffEngine, status
from app.logic.buff_catalog import BuffDefinition, CATALOG
from app.validate.api.buff import BuffGrantInput


def grant(id, magnitude, source='a', **kwargs):
    return SimpleNamespace(id=id, definition='test', scope='personal', target_id=1,
        source=source, magnitude=magnitude, revoked_at=kwargs.get('revoked_at'),
        expires_at=kwargs.get('expires_at'), remaining_uses=kwargs.get('remaining_uses'))


def test_scope_and_uses_validation():
    with pytest.raises(ValidationError):
        BuffGrantInput(definition='test', scope='global', source='x', uses=1)
    with pytest.raises(ValidationError):
        BuffGrantInput(definition='test', scope='personal', source='x')
    BuffGrantInput(definition='test', scope='personal', target_id=1, source='x', uses=1)


def test_status_transitions():
    assert status(grant(1, 1)) == 'active'
    assert status(grant(1, 1, remaining_uses=0)) == 'exhausted'
    assert status(grant(1, 1, expires_at=datetime.now(timezone.utc)-timedelta(seconds=1))) == 'expired'
    assert status(grant(1, 1, revoked_at=datetime.now(timezone.utc))) == 'revoked'


async def run_organ_list_only_includes_own_organization_grants():
    from unittest.mock import AsyncMock

    CATALOG['test'] = BuffDefinition('test', 'Test', 'Description', 'buff', '+{value}')
    try:
        engine = BuffEngine(None)
        engine._context = AsyncMock(return_value={'user_id': 1, 'organ_id': 2})
        own = grant(1, 3)
        own.scope, own.target_id = 'organization', 2
        other = grant(2, 4)
        other.scope, other.target_id = 'organization', 3
        personal = grant(3, 5)
        engine.relevant = AsyncMock(return_value=[own, other, personal])
        result = await engine.list_organ(1, False, 0, 5)
        assert result['pages'] == 1
        assert result['items'][0]['bonus'] == '+3'
        assert len(result['items'][0]['sources']) == 1
        await engine.list_organ(1, True, 0, 5)
        engine.relevant.assert_awaited_with({'user_id': 1, 'organ_id': 2}, history=True)
    finally:
        CATALOG.pop('test')


async def run_organ_list_requires_membership():
    from unittest.mock import AsyncMock
    from app.exception.organ import DontMemberError

    engine = BuffEngine(None)
    engine._context = AsyncMock(return_value={'user_id': 1, 'organ_id': None})
    with pytest.raises(DontMemberError):
        await engine.list_organ(1, False, 0, 5)


def test_organ_buff_listing():
    import asyncio
    asyncio.run(run_organ_list_only_includes_own_organization_grants())
    asyncio.run(run_organ_list_requires_membership())


def test_grant_info_includes_unset_and_set_revocation():
    from app.db.models.buff import BuffGrantDB
    from app.service.buff import BuffService

    row = BuffGrantDB(id=1, definition='test', scope='personal', target_id=1,
        source='a', magnitude=1, expires_at=None, remaining_uses=None, actor_id=1)
    assert 'revoked_at' not in row.model_dump()
    active = BuffService.grant_info(row)
    assert active.revoked_at is None
    assert active.status == 'active'

    row.revoked_at = datetime.now(timezone.utc)
    revoked = BuffService.grant_info(row)
    assert revoked.revoked_at == row.revoked_at
    assert revoked.status == 'revoked'


def test_aggregation_conditions_cap_and_sources():
    CATALOG['test'] = BuffDefinition('test', 'Test', 'Description', 'buff', '+{value}',
        action='battle', across_sources='add', cap=5)
    try:
        rows = [grant(1, 3), grant(2, 3, 'b'), grant(3, 1, 'c')]
        assert BuffEngine.aggregate(rows, {'action':'other'}) == ({}, {})
        values, used = BuffEngine.aggregate(rows, {'action':'battle'})
        assert values == {'test': 5}
        assert [x.id for x in used['test']] == [1, 2]
    finally:
        CATALOG.pop('test')


def test_strongest_compares_same_source_totals():
    CATALOG['test'] = BuffDefinition('test', 'Test', 'Description', 'buff', '+{value}',
        same_source='add', across_sources='strongest')
    try:
        values, used = BuffEngine.aggregate([grant(1, 2), grant(2, 2), grant(3, 3, 'b')], {})
        assert values == {'test': 4}
        assert [x.id for x in used['test']] == [1, 2]
    finally:
        CATALOG.pop('test')


async def run_action_spends_only_reported_effects_and_retry_is_idempotent():
    from unittest.mock import AsyncMock
    from app.db.models.buff import BuffActionDB

    row = grant(1, 2, remaining_uses=2)
    CATALOG['test'] = BuffDefinition('test', 'Test', 'Description', 'buff', '+{value}', action='battle')
    class Scalar:
        def __init__(self, value): self.value = value
        def scalar_one_or_none(self): return self.value
    class Session:
        def __init__(self): self.record = None
        async def execute(self, query): return Scalar(self.record)
        def add(self, obj):
            assert isinstance(obj, BuffActionDB)
            self.record = obj
        async def flush(self): pass
    try:
        session = Session()
        engine = BuffEngine(session)
        engine.dao.lock = AsyncMock()
        engine.dao.action = AsyncMock(side_effect=lambda *_: session.record)
        engine._context = AsyncMock(return_value={'user_id': 1})
        engine.relevant = AsyncMock(return_value=[row])
        callback = AsyncMock(return_value=({'damage': 10}, ['test']))
        assert await engine.apply_action(1, 'unique', 'battle', callback) == {'damage': 10}
        assert row.remaining_uses == 1
        assert await engine.apply_action(1, 'unique', 'battle', callback) == {'damage': 10}
        assert row.remaining_uses == 1
        assert callback.await_count == 1
        with pytest.raises(Exception):
            await engine.apply_action(1, 'unique', 'other', callback)
    finally:
        CATALOG.pop('test')


async def run_action_failure_does_not_spend_uses():
    from unittest.mock import AsyncMock
    row = grant(1, 2, remaining_uses=2)
    CATALOG['test'] = BuffDefinition('test', 'Test', 'Description', 'buff', '+{value}', action='battle')
    class Scalar:
        def scalar_one_or_none(self): return None
    class Session:
        async def execute(self, query): return Scalar()
    try:
        engine = BuffEngine(Session())
        engine.dao.lock = AsyncMock()
        engine.dao.action = AsyncMock(return_value=None)
        engine._context = AsyncMock(return_value={'user_id': 1})
        engine.relevant = AsyncMock(return_value=[row])
        callback = AsyncMock(side_effect=RuntimeError('failed'))
        with pytest.raises(RuntimeError):
            await engine.apply_action(1, 'unique', 'battle', callback)
        assert row.remaining_uses == 2
    finally:
        CATALOG.pop('test')


def test_action_spends_only_reported_effects_and_retry_is_idempotent():
    import asyncio
    asyncio.run(run_action_spends_only_reported_effects_and_retry_is_idempotent())


def test_action_failure_does_not_spend_uses():
    import asyncio
    asyncio.run(run_action_failure_does_not_spend_uses())


def test_item_grants_personal_effect_with_item_source(monkeypatch):
    import asyncio
    from unittest.mock import AsyncMock
    from app.logic.item import ItemLogic
    from app.logic.buff import BuffEngine
    give = AsyncMock()
    monkeypatch.setattr(BuffEngine, 'grant', give)
    subject = SimpleNamespace(user_id=7, dao=SimpleNamespace(session=object()),
        _consume_self=AsyncMock(return_value='consumed'))
    query = SimpleNamespace(stack_id=10, quantity=1)
    sketch = SimpleNamespace(id=12)
    result = asyncio.run(ItemLogic._use_buff(subject, sketch, query,
        {'definition':'test', 'uses':3}, 'grant_buff'))
    assert result == 'consumed'
    data = give.await_args.args[0]
    assert (data.scope, data.target_id, data.source, data.uses) == ('personal', 7, 'item:12', 3)


def test_item_grant_failure_propagates_for_transaction_rollback(monkeypatch):
    import asyncio
    from unittest.mock import AsyncMock
    from app.logic.item import ItemLogic
    from app.logic.buff import BuffEngine
    monkeypatch.setattr(BuffEngine, 'grant', AsyncMock(side_effect=RuntimeError('grant failed')))
    subject = SimpleNamespace(user_id=7, dao=SimpleNamespace(session=object()),
        _consume_self=AsyncMock(return_value='consumed'))
    with pytest.raises(RuntimeError, match='grant failed'):
        asyncio.run(ItemLogic._use_buff(subject, SimpleNamespace(id=12),
            SimpleNamespace(stack_id=10, quantity=1), {'definition':'test'}, 'grant_buff'))
