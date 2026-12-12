from datetime import datetime
from typing import Literal

from pydantic import Field, field_validator

from app.logic.achievement_catalog import AchievementRarity
from app.validate.api.base import AnswerBaseBody, AnswerBaseInfo, BaseAPIValidate
from app.validate.api.item import ItemInfo


class AnswerMetricsRestore(AnswerBaseBody):
    status: Literal['restored', 'no_history']


class ResourceReward(BaseAPIValidate):
    item_tag: str
    quantity: int
    item: ItemInfo | None = None


class AchievementCatalogEntry(AnswerBaseBody):
    code: str
    name: str
    emodzi: str
    custom_emodzi_id: str | None = None
    description: str
    rarity: AchievementRarity
    points: int
    points_item: ItemInfo | None = None
    metric: str
    threshold: int
    resource_reward: ResourceReward | None = None
    additional_rewards: list[ResourceReward] = Field(default_factory=list)


class AchievementProgress(AchievementCatalogEntry):
    current_value: int
    earned_at: datetime | None = None
    earned_points: int | None = None
    showcase_position: int | None = None


class AchievementSeriesPage(BaseAPIValidate):
    series: list[list[AchievementProgress]]
    templates: list[str | None]
    page: int
    pages: int


class ProfileAchievement(BaseAPIValidate):
    code: str
    name: str
    emodzi: str
    custom_emodzi_id: str | None = None
    description: str
    rarity: AchievementRarity
    showcase_position: int


class AnswerProfileInfo(AnswerBaseInfo):
    achievements: list[ProfileAchievement] = Field(default_factory=list)


class AchievementBalance(AnswerBaseBody):
    balance: int = 0
    total_earned: int = 0
    total_spent: int = 0


class AchievementStatistics(AnswerBaseBody):
    earned: int
    total: int
    earned_by_rarity: dict[AchievementRarity, int]


class AchievementShowcase(BaseAPIValidate):
    codes: list[str] = Field(max_length=3, description='Коды достижений по порядку витрины')

    @field_validator('codes')
    @classmethod
    def validate_unique_codes(cls, codes: list[str]) -> list[str]:
        if len(set(codes)) != len(codes):
            raise ValueError('Коды достижений должны быть уникальными')
        return codes
