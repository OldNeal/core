import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from pydantic import ValidationError

from app.exception.base import ParametrValidationException, PermissionException
from app.logic.action import ActionLogic
import app.logic.action_catalog as catalog
from app.logic.action_catalog import ACTIONS, Action, item_actions
from app.validate.api.action import QueryAction
from app.validate.api.beyonder import AnswerMeditation
from app.validate.api.item import AnswerItemChange, QueryItemUse


def run(coro):
    return asyncio.run(coro)


def logic_for(beyonder=None):
    logic = ActionLogic.__new__(ActionLogic)
    logic.user_id = logic.purpose_user_id = 1
    logic.dao = SimpleNamespace(
        user=SimpleNamespace(lock_inventories=AsyncMock(return_value=True)),
        achievement=SimpleNamespace(lock_history_awards=AsyncMock()),
    )
    logic.get_user = AsyncMock(return_value=SimpleNamespace(beyonder=beyonder))
    logic.meditate = AsyncMock(return_value=AnswerMeditation.model_construct())
    logic._apply_meditation = AsyncMock(return_value=AnswerMeditation.model_construct())
    logic.study_method_action = AsyncMock()
    logic.use = AsyncMock(return_value=AnswerItemChange.model_construct())
    return logic


def test_catalog_defaults_and_item_metadata_merge():
    assert ACTIONS['meditate'].source == 'default'
    assert ACTIONS['study_method_action'].source == 'default'
    sketch = SimpleNamespace(tag='ordinary', actions={'legacy': {'handler': 'restore_question_limit'}})
    assert item_actions(sketch)['legacy']['handler'] == 'restore_question_limit'


def test_default_action_dispatch_and_forged_source():
    logic = logic_for()
    answer = run(logic.execute(QueryAction(code='meditate', points=3)))
    assert (answer.code, answer.source) == ('meditate', 'default')
    assert answer.result is logic.meditate.return_value
    logic.meditate.assert_awaited_once_with(3)
    # The caller cannot select a more privileged source for a code.
    with pytest.raises((ValidationError, ParametrValidationException)):
        query = QueryAction.model_validate({'code': 'meditate', 'points': 3, 'source': 'ability'})
        run(logic.execute(query))


@pytest.mark.parametrize('points', [None, 0, -1])
def test_invalid_points_never_dispatch(points):
    logic = logic_for()
    with pytest.raises((ValidationError, ParametrValidationException)):
        query = QueryAction(code='meditate', points=points)
        run(logic.execute(query))
    logic.meditate.assert_not_awaited()
    logic._apply_meditation.assert_not_awaited()


@pytest.mark.parametrize('beyonder', [
    None,
    SimpleNamespace(is_die=True, ga_id=None, seq_number=4, seq=SimpleNamespace(path_id=2)),
    SimpleNamespace(is_die=False, ga_id=1, seq_number=4, seq=SimpleNamespace(path_id=2)),
    SimpleNamespace(is_die=False, ga_id=None, seq_number=5, seq=SimpleNamespace(path_id=2)),
    SimpleNamespace(is_die=False, ga_id=None, seq_number=4, seq=SimpleNamespace(path_id=3)),
])
def test_ability_requires_matching_living_beyonder(monkeypatch, beyonder):
    monkeypatch.setitem(ACTIONS, 'test_ability', Action(
        source='ability', name='Test', description='Test', handler='meditate',
        path_ids=[2], sequences=[4], price=7,
    ))
    logic = logic_for(beyonder)
    with pytest.raises(PermissionException):
        run(logic.execute(QueryAction(code='test_ability', points=2)))
    logic.meditate.assert_not_awaited()
    logic._apply_meditation.assert_not_awaited()


def test_eligible_ability_uses_catalog_price(monkeypatch):
    monkeypatch.setitem(ACTIONS, 'test_ability', Action(
        source='ability', name='Test', description='Test', handler='meditate',
        path_ids=[2], sequences=[4], price=7,
    ))
    logic = logic_for(SimpleNamespace(is_die=False, ga_id=None, seq_number=4, seq=SimpleNamespace(path_id=2)))
    answer = run(logic.execute(QueryAction(code='test_ability', points=2)))
    assert (answer.code, answer.source) == ('test_ability', 'ability')
    logic.dao.user.lock_inventories.assert_awaited_once_with(1)
    logic._apply_meditation.assert_awaited_once_with(logic.get_user.return_value, 2, 7)


def test_generic_item_action_delegates_and_rejects_mismatched_action():
    logic = logic_for()
    item = QueryItemUse(item_id=12, stack_id=3, action='restore_question_limit')
    answer = run(logic.execute(QueryAction(code='restore_question_limit', item=item)))
    assert (answer.code, answer.source) == ('restore_question_limit', 'item')
    assert answer.result is logic.use.return_value
    assert logic.use.await_count == 1
    with pytest.raises(ParametrValidationException):
        run(logic.execute(QueryAction(code='another_action', item=item)))
    assert logic.use.await_count == 1


def test_catalog_item_actions_merge_with_legacy_priority(tmp_path, monkeypatch):
    metadata = {
        'defaults': {
            'meditate': {'name': 'Meditate', 'description': 'Meditate', 'handler': 'meditate'},
            'study_method_action': {'name': 'Study', 'description': 'Study', 'handler': 'study_method_action'},
        },
        'abilities': {},
        'items': {'potion': {
            'restore': {'handler': 'restore_activity_limit', 'points': 5, 'button_text': 'Restore'},
            'bonus': {'handler': 'restore_question_limit', 'button_text': 'Bonus'},
        }},
    }
    path = tmp_path / 'actions.json'
    path.write_text(json.dumps(metadata), encoding='utf-8')
    _, items = catalog.load_catalog(path)
    monkeypatch.setattr(catalog, '_ITEMS', items)
    sketch = SimpleNamespace(tag='potion', actions={
        'restore': {'handler': 'restore_activity_limit', 'points': 9},
        'legacy': {'handler': 'restore_llm_limit'},
    })
    actions = item_actions(sketch)
    assert actions['restore']['points'] == 9
    assert actions['bonus']['handler'] == 'restore_question_limit'
    assert actions['legacy']['handler'] == 'restore_llm_limit'

    logic = logic_for()
    del logic.use
    logic.dao.item_sketch = SimpleNamespace(query_by_id=AsyncMock(return_value=sketch))
    sketch.parameters = {}
    logic._restore_question_limit = AsyncMock(return_value=AnswerItemChange.model_construct())
    query = QueryAction(code='bonus', item=QueryItemUse(item_id=12, stack_id=3))
    run(logic.execute(query))
    logic._restore_question_limit.assert_awaited_once_with(sketch, 3, 1)
