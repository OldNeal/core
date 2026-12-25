import json
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.validate.api.buff import Scope
from .base import BuffDefinition, Policy


ANSWER_REWARD_ACTION = 'question_answer'
MAX_POINTS = 1_000_000
EffectCode = Annotated[str, Field(pattern=r'^[a-z][a-z0-9_]{0,99}$')]
SequenceNumber = Annotated[int, Field(ge=-1, le=9)]


class EffectSettings(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=80)
    description: str = Field(min_length=1, max_length=200)
    kind: Literal['buff', 'debuff']
    action: Literal['question_answer']
    magnitude: int = Field(default=1, ge=1, le=MAX_POINTS)
    cap: int | None = Field(default=None, ge=1, le=MAX_POINTS)
    same_source: Policy = 'reject'
    across_sources: Literal['add', 'strongest', 'reject'] = 'add'
    scopes: list[Scope] = Field(default_factory=lambda: ['personal', 'organization', 'global'], min_length=1)
    sequences: list[SequenceNumber] | None = Field(default=None, min_length=1)

    @model_validator(mode='after')
    def validate_settings(self):
        if self.cap is not None and self.magnitude > self.cap:
            raise ValueError('Величина эффекта превышает предел')
        if len(set(self.scopes)) != len(self.scopes):
            raise ValueError('Повторяющийся тип получателя')
        if self.sequences and len(set(self.sequences)) != len(self.sequences):
            raise ValueError('Повторяющаяся Последовательность')
        return self

    def definition(self, key: str) -> BuffDefinition:
        condition = 'За правильный ответ'
        predicate = None
        if self.sequences:
            condition += ' · Последовательности ' + ', '.join(map(str, self.sequences))
            predicate = self.matches_sequence
        sign = '+' if self.kind == 'buff' else '−'
        return BuffDefinition(
            key=key, name=self.name, description=self.description, kind=self.kind,
            action=self.action, condition=condition, predicate=predicate,
            bonus=sign + '{value:g} очков активности', default_magnitude=self.magnitude,
            scopes=tuple(self.scopes), cap=self.cap, same_source=self.same_source,
            across_sources=self.across_sources,
        )

    def matches_sequence(self, context: dict) -> bool:
        return context.get('sequence') in self.sequences


class CatalogSettings(BaseModel):
    model_config = ConfigDict(extra='forbid')
    effects: dict[EffectCode, EffectSettings]


def _unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'Повторяющийся ключ в каталоге эффектов: {key}')
        result[key] = value
    return result


def load_catalog(path: Path) -> dict[str, BuffDefinition]:
    with path.open(encoding='utf-8') as file:
        settings = CatalogSettings.model_validate(json.load(file, object_pairs_hook=_unique_keys))
    reserved = {'madness', 'madness_growth', 'madness_calming'}
    conflicts = reserved & settings.effects.keys()
    if conflicts:
        raise ValueError(f'Коды системных эффектов зарезервированы: {", ".join(sorted(conflicts))}')
    return {key: effect.definition(key) for key, effect in settings.effects.items()}


CATALOG = load_catalog(Path(__file__).with_name('metadata.json'))
