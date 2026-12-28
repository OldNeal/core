"""Validated metadata for default, ability, and item actions."""

from copy import deepcopy
from dataclasses import dataclass
import json
from pathlib import Path
from typing import Literal

from app.logic.buff import BuffEngine
from app.logic.buff_catalog import CATALOG
from app.validate.api.buff import BuffGrantInput


@dataclass(frozen=True)
class Action:
    source: Literal['default', 'ability']
    name: str
    description: str
    handler: Literal['meditate', 'study_method_action', 'grant_buff']
    path_ids: list[int] | None
    sequences: list[int] | None
    price: int
    buff: BuffGrantInput | None = None


_ACTION_HANDLERS = {'meditate', 'study_method_action', 'grant_buff'}
ITEM_HANDLERS = {
    'restore_activity_limit', 'restore_question_limit', 'restore_llm_limit',
    'send_notification', 'grant_buff', 'remove_buff', 'reduce_madness',
    'set_mode', 'disable_mode',
}
_DEFAULT_CODES = {'meditate', 'study_method_action'}


def _mapping(value, label):
    if not isinstance(value, dict) or any(not isinstance(key, str) or not key for key in value):
        raise ValueError(f'{label} must be an object with nonempty string keys')
    return value


def _ids(value, label, minimum, maximum=None):
    if value is None:
        return None
    if not isinstance(value, list) or not value:
        raise ValueError(f'{label} must be a nonempty list')
    for item in value:
        if type(item) is not int or item < minimum or (maximum is not None and item > maximum):
            raise ValueError(f'{label}: invalid ID or sequence number')
    return value


def _buff_settings(fields, source, scope='personal'):
    buff = BuffGrantInput(
        definition=fields['definition'], scope=scope, target_id=1, source=source,
        magnitude=fields.get('magnitude'), duration_seconds=fields.get('duration_seconds'),
        uses=fields.get('uses'),
    )
    BuffEngine.validate_definition(buff)
    return buff


def _item_actions(value, label):
    actions = _mapping(value, label)
    for code, metadata in actions.items():
        if len(code) > 100 or not code.strip():
            raise ValueError(f'{label}: invalid action code')
        _mapping(metadata, f'{label}.{code}')
        if not isinstance(metadata.get('description', ''), str) or not isinstance(metadata.get('arguments', {}), dict):
            raise ValueError(f'{label}.{code}: expected text description and object arguments')
        handler = metadata.get('handler', code)
        if not isinstance(handler, str) or handler not in ITEM_HANDLERS:
            raise ValueError(f'{label}.{code}: unsupported item handler {handler!r}')
        if not isinstance(metadata.get('button_text'), str) or not metadata['button_text'].strip():
            raise ValueError(f'{label}.{code}: button_text is required')
        if handler == 'set_mode':
            if metadata.get('uses') is not None or metadata.get('duration_seconds') is not None:
                raise ValueError(f'{label}.{code}: modes last until disabled')
            _buff_settings(metadata, 'item:catalog')
        if handler == 'grant_buff':
            scope = metadata.get('scope', 'personal')
            if scope not in ('personal', 'organization'):
                raise ValueError(f'{label}.{code}: unsupported item scope')
            buff = _buff_settings(metadata, 'item:catalog', scope)
            if scope == 'organization' and (not buff.duration_seconds or CATALOG[buff.definition].kind != 'buff'):
                raise ValueError(f'{label}.{code}: expected a timed organization buff')
        if handler == 'reduce_madness' and metadata.get('allow_multiple') is not False:
            raise ValueError(f'{label}.{code}: use one potion at a time')
        if handler == 'restore_activity_limit' and (type(metadata.get('points')) is not int or metadata['points'] <= 0):
            raise ValueError(f'{label}.{code}: points must be a positive integer')
    handlers = {meta.get('handler', code) for code, meta in actions.items()}
    if ('set_mode' in handlers) != ('disable_mode' in handlers):
        raise ValueError(f'{label}: set_mode and disable_mode must be configured together')
    return actions


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'duplicate key: {key}')
        result[key] = value
    return result


def load_catalog(path=None):
    with Path(path or Path(__file__).with_name('metadata.json')).open(encoding='utf-8-sig') as file:
        data = json.load(file, object_pairs_hook=_unique_pairs)
    _mapping(data, 'catalog')
    if set(data) != {'defaults', 'abilities', 'items'}:
        raise ValueError('catalog must contain exactly defaults, abilities and items')
    defaults = _mapping(data['defaults'], 'defaults')
    abilities = _mapping(data['abilities'], 'abilities')
    if set(defaults) != _DEFAULT_CODES or set(defaults) & set(abilities):
        raise ValueError('default codes must be meditate and study_method_action and must be unique')
    actions = {}
    for source, entries in (('default', defaults), ('ability', abilities)):
        for code, entry in entries.items():
            if len(code) > 100 or not code.strip():
                raise ValueError(f'{source}: invalid action code')
            _mapping(entry, code)
            if set(entry) - {'name', 'description', 'handler', 'path_ids', 'sequences', 'price', 'buff'}:
                raise ValueError(f'{code}: unknown action fields')
            if any(not isinstance(entry.get(field), str) or not entry[field].strip()
                   for field in ('name', 'description')):
                raise ValueError(f'{code}: name and description must be nonempty strings')
            handler = entry.get('handler')
            if not isinstance(handler, str) or handler not in _ACTION_HANDLERS:
                raise ValueError(f'{code}: unsupported handler {handler!r}')
            if source == 'default' and ('sequences' in entry or 'path_ids' in entry):
                raise ValueError(f'{code}: only abilities accept sequence and path restrictions')
            if source == 'default' and handler != code:
                raise ValueError(f'{code}: default handler must match its code')
            if source == 'ability' and handler == 'study_method_action':
                raise ValueError(f'{code}: study is a default action')
            buff = None
            if handler == 'grant_buff':
                fields = _mapping(entry.get('buff'), f'{code}.buff')
                if set(fields) - {'definition', 'magnitude', 'duration_seconds', 'uses'}:
                    raise ValueError(f'{code}: unsupported buff fields')
                buff = _buff_settings(fields, f'ability:{code}')
            elif 'buff' in entry:
                raise ValueError(f'{code}: buff requires grant_buff')
            path_ids = _ids(entry.get('path_ids'), f'{code}.path_ids', 1)
            sequences = _ids(entry.get('sequences'), f'{code}.sequences', 0, 9)
            if source == 'ability' and not sequences:
                raise ValueError(f'{code}: abilities require sequences')
            price = entry.get('price', 100 if handler == 'meditate' else 1)
            if source == 'ability' and 'price' not in entry:
                raise ValueError(f'{code}: ability price is required')
            if type(price) is not int or price <= 0:
                raise ValueError(f'{code}: price must be a positive integer')
            if handler == 'study_method_action' and price != 1:
                raise ValueError(f'{code}: study price must be 1')
            actions[code] = Action(source, entry['name'], entry['description'], handler,
                                   path_ids, sequences, price, buff)
    items = _mapping(data['items'], 'items')
    for tag, entries in items.items():
        _item_actions(entries, f'items.{tag}')
    return actions, items


ACTIONS, _ITEMS = load_catalog()


def item_actions(sketch) -> dict:
    """Return catalog actions for a sketch, with legacy database actions overriding them."""
    legacy = sketch.actions or {}
    merged = deepcopy(_ITEMS.get(getattr(sketch, 'tag', None), {}))
    merged.update(deepcopy(legacy))
    return merged


__all__ = ['ACTIONS', 'Action', 'item_actions', 'load_catalog']
