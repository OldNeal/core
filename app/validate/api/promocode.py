from datetime import datetime

from pydantic import Field, StringConstraints, model_validator
from typing import Annotated

from app.validate.api.base import AnswerBaseBody, BaseAPIValidate, Page
from app.validate.api.item import ItemInfo


PromoCode = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class PromoCodeReward(BaseAPIValidate):
    item_id: int = Field(gt=0, description='ID записи ItemDB в инвентаре автора')
    quantity: int = Field(gt=0, description='Количество за одну активацию')


class QueryPromoCodeCreate(BaseAPIValidate):
    code: PromoCode
    items: list[PromoCodeReward] = Field(min_length=1)
    total_activation_limit: int = Field(default=1, gt=0, le=2147483647)
    user_activation_limit: int | None = Field(
        default=1, ge=0, le=2147483647,
        description='Количество активаций на пользователя. По умолчанию одна за всё время',
    )
    activation_cooldown_seconds: int = Field(
        default=0, ge=0, le=2147483647,
        description='Интервал между активациями в секундах. Можно не указывать, по умолчанию 0',
    )

    @model_validator(mode='after')
    def unique_items(self):
        if len({item.item_id for item in self.items}) != len(self.items):
            raise ValueError('Каждый предмет указывается один раз')
        return self


class QueryPromoCodeSettings(BaseAPIValidate):
    total_activation_limit: int | None = Field(default=None, ge=0, le=2147483647)
    user_activation_limit: int | None = Field(default=None, ge=0, le=2147483647)
    activation_cooldown_seconds: int | None = Field(default=None, ge=0, le=2147483647)


class QueryPromoCodeActivate(BaseAPIValidate):
    code: PromoCode


class QueryPromoCodeExists(BaseAPIValidate):
    code: PromoCode


class AnswerPromoCodeExists(AnswerBaseBody):
    exists: bool


class PromoCodeItemInfo(BaseAPIValidate):
    sketch_id: int
    quantity: int
    data: dict


class PromoCodeInfo(AnswerBaseBody):
    id: int
    code: str
    owner_id: int | None
    total_activation_limit: int | None
    user_activation_limit: int | None
    activation_cooldown_seconds: int
    total_activation_count: int
    items: list[PromoCodeItemInfo]


class AnswerPromoCodes(AnswerBaseBody):
    items: list[PromoCodeInfo]
    has_next: bool
    count: int = 0
    page: Page | None = None
    per_page: int = 5


class AnswerPromoCodeActivation(AnswerBaseBody):
    promo_code: PromoCodeInfo
    items: list[ItemInfo]
    activation_count: int
    last_activated_at: datetime
