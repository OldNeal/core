import json
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.validate.api.buff import Scope
from .base import BuffDefinition, Policy


ANSWER_REWARD_ACTION = 'question_answer'
MESSAGE_REWARD_ACTION = 'activity_message'
VOICE_REWARD_ACTION = 'activity_voice'
MAX_POINTS = 1_000_000
EffectCode = Annotated[str, Field(pattern=r'^[a-z][a-z0-9_]{0,99}$')]
SequenceNumber = Annotated[int, Field(ge=-1, le=9)]


class EffectSettings(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=80)
    description: str = Field(min_length=1, max_length=200)
    kind: Literal['buff', 'debuff']
    action: Literal['question_answer', 'activity_message', 'activity_voice', 'activity_limit', 'madness_modifier', 'meditation', 'madness_growth_reduction']
    magnitude: int = Field(default=1, ge=1, le=MAX_POINTS)
    cap: int | None = Field(default=None, ge=1, le=MAX_POINTS)
    same_source: Policy = 'reject'
    max_active_per_source: int | None = Field(default=None, ge=1)
    across_sources: Literal['add', 'strongest', 'reject'] = 'add'
    scopes: list[Scope] = Field(default_factory=lambda: ['personal', 'organization', 'global'], min_length=1)
    sequences: list[SequenceNumber] | None = Field(default=None, min_length=1)

    @model_validator(mode='after')
    def validate_settings(self):
        if self.cap is not None and self.magnitude > self.cap:
            raise ValueError('Величина эффекта превышает предел')
        if self.max_active_per_source is not None and self.same_source != 'add':
            raise ValueError('Ограничение числа активных эффектов требует режима add')
        if len(set(self.scopes)) != len(self.scopes):
            raise ValueError('Повторяющийся тип получателя')
        if self.sequences and len(set(self.sequences)) != len(self.sequences):
            raise ValueError('Повторяющаяся Последовательность')
        return self

    def definition(self, key: str) -> BuffDefinition:
        condition = {'question_answer': 'За правильный ответ', 'activity_message': 'За сообщение',
                     'activity_voice': 'За минуту голосовой активности',
                     'activity_limit': 'Суточный лимит активности',
                     'madness_modifier': 'Ежедневное изменение безумия',
                     'meditation': 'При медитации',
                     'madness_growth_reduction': 'При ежедневном росте безумия'}[self.action]
        predicate = None
        if self.sequences:
            condition += ' · Последовательности ' + ', '.join(map(str, self.sequences))
            predicate = self.matches_sequence
        sign = '+' if self.kind == 'buff' else '−'
        unit = {'madness_modifier': 'безумия в день', 'meditation': 'очков снятого безумия',
                'madness_growth_reduction': '% защиты от роста безумия'}.get(self.action, 'очков активности')
        return BuffDefinition(
            key=key, name=self.name, description=self.description, kind=self.kind,
            action=self.action, condition=condition, predicate=predicate,
            bonus=sign + '{value:g} ' + unit, default_magnitude=self.magnitude,
            scopes=tuple(self.scopes), cap=self.cap, same_source=self.same_source,
            across_sources=self.across_sources,
            max_active_per_source=self.max_active_per_source,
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
    reserved = {'madness', 'madness_growth', 'madness_calming', 'new_year_message',
                'new_year_voice', 'new_year_answer', 'new_year_limit'}
    conflicts = reserved & settings.effects.keys()
    if conflicts:
        raise ValueError(f'Коды системных эффектов зарезервированы: {", ".join(sorted(conflicts))}')
    return {key: effect.definition(key) for key, effect in settings.effects.items()}


CATALOG = load_catalog(Path(__file__).with_name('metadata.json'))
