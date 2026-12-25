from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.db.models.promocode import PromoCodeBuffDB
from app.logic.buff_catalog import BuffDefinition, CATALOG
from app.validate.api.promocode import PromoCodeBuffInfo, QueryPromoCodeCreate


@pytest.fixture
def catalog(monkeypatch):
    monkeypatch.setitem(CATALOG, 'promo_test', BuffDefinition(
        'promo_test', 'Test', 'Description', 'buff', '+{value:g}', scopes=('personal',),
    ))
    monkeypatch.setitem(CATALOG, 'promo_system', BuffDefinition(
        'promo_system', 'System', 'Description', 'debuff', '{value:g}', system_source='system',
    ))
    monkeypatch.setitem(CATALOG, 'promo_chat', BuffDefinition(
        'promo_chat', 'Chat', 'Description', 'buff', '{value:g}', scopes=('chat',),
    ))


def test_rewards_and_validation(catalog):
    query = QueryPromoCodeCreate(code='test', buffs=[{'definition': 'promo_test'}])
    assert query.items == [] and query.buffs[0].magnitude is None
    assert QueryPromoCodeCreate(code='test', items=[{'item_id': 1, 'quantity': 1}]).buffs == []
    assert QueryPromoCodeCreate(code='test', items=[{'item_id': 1, 'quantity': 1}], buffs=[{'definition': 'promo_test'}])
    for buffs in ([], [{'definition': 'unknown'}], [{'definition': 'promo_system'}],
                  [{'definition': 'promo_chat'}], [{'definition': 'promo_test', 'magnitude': 0}],
                  [{'definition': 'promo_test', 'uses': 0}],
                  [{'definition': 'promo_test'}, {'definition': 'promo_test'}]):
        with pytest.raises(ValidationError):
            QueryPromoCodeCreate(code='test', buffs=buffs)


def test_promo_buff_display(catalog):
    row = PromoCodeBuffDB(definition='promo_test', magnitude=2, duration_seconds=60, uses=3)
    info = PromoCodeBuffInfo.model_validate(row)
    assert info.name == 'Test' and info.bonus == '+2'
    assert info.duration_seconds == 60 and info.uses == 3
