"""Каталог эффектов и правила их применения в игровых действиях."""
from dataclasses import dataclass
from math import isfinite
from typing import Callable, Literal

Policy = Literal['add', 'strongest', 'extend', 'refresh', 'reject']


@dataclass(frozen=True)
class BuffDefinition:
    """Ключ совпадает с ключом CATALOG. Шаблон bonus принимает {value}.

    action ограничивает вид действия. predicate получает user_id, organ_id,
    sequence, chat_id, server_id, action и данные игрового действия. В меню
    доступны только данные игрока и выбранный вид действия. Для необязательных
    полей действия используй context.get(). Текст условия задаётся в condition.

    same_source относится к одной цели и одному источнику. across_sources
    определяет сочетание выдач при действии. При reject работает первый
    источник, пока не закончится его эффект. Остальные сохраняют свои сроки.
    """
    key: str
    name: str
    description: str
    kind: Literal['buff', 'debuff']
    bonus: str
    condition: str | None = None
    action: str | None = None
    predicate: Callable[[dict], bool] | None = None
    same_source: Policy = 'reject'
    across_sources: Literal['add', 'strongest', 'reject'] = 'add'
    cap: float | None = None
    system_source: str | None = None
    bonus_formatter: Callable[[float], str] | None = None
    default_magnitude: float = 1
    scopes: tuple[str, ...] | None = None
    max_active_per_source: int | None = None

    def __post_init__(self):
        if self.same_source not in ('add', 'strongest', 'extend', 'refresh', 'reject'):
            raise ValueError('Invalid same-source policy')
        if self.across_sources not in ('add', 'strongest', 'reject'):
            raise ValueError('Invalid across-sources policy')
        if self.cap is not None and (not isfinite(self.cap) or self.cap <= 0):
            raise ValueError('Effect cap must be positive and finite')
