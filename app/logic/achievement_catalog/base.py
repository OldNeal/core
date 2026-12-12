from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.db.models.achievement import UserMetricsDB


class AchievementRarity(StrEnum):
    COMMON = 'common'
    UNCOMMON = 'uncommon'
    RARE = 'rare'
    EPIC = 'epic'
    LEGENDARY = 'legendary'
    MYTHICAL = 'mythical'
    TRANSCENDENT = 'transcendent'


@dataclass(frozen=True)
class ResourceReward:
    item_tag: str
    quantity: int


@dataclass(frozen=True)
class Achievement:
    code: str
    metric: str
    threshold: int
    name: str
    description: str
    rarity: AchievementRarity
    points: int
    resource_reward: ResourceReward | None = None
    emodzi: str = '🏅'
    custom_emodzi_id: str | None = None
    additional_rewards: tuple[ResourceReward, ...] = ()

    def value(self, metrics: 'UserMetricsDB | None') -> int:
        if self.metric.startswith('history.'):
            return 0
        if metrics is None:
            return 0
        field, _, key = self.metric.partition('.')
        value = getattr(metrics, field)
        if self.metric == 'answers_overall.incorrect':
            return value.get('total', 0) - value.get('correct', 0)
        return value.get(key, 0) if key else value
