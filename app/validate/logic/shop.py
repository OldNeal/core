from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.constants import MAX_STACK_QUANTITY

Code = Annotated[str, StringConstraints(pattern=r'^[a-zA-Z0-9_-]{1,64}$')]
Quantity = Annotated[int, Field(strict=True, gt=0, le=MAX_STACK_QUANTITY)]
Limit = Annotated[int, Field(strict=True, ge=0, le=MAX_STACK_QUANTITY)]
Period = Literal['day', 'week', 'month', 'custom']


class ShopModel(BaseModel):
    model_config = ConfigDict(extra='forbid')


class Conditions(ShopModel):
    users: list[Quantity] | None = None
    paths: list[str] | None = None
    sequences: list[Annotated[int, Field(strict=True, ge=-1, le=9)]] | None = None
    organizations: list[Quantity] | None = None
    organ_member: bool | None = None
    ranks: list[Annotated[int, Field(strict=True, ge=0)]] | None = None
    items: dict[str, Quantity] = Field(default_factory=dict)
    beyonder: bool | None = None
    alive: bool | None = None


class PeriodLimit(ShopModel):
    quantity: Limit
    seconds: Annotated[int, Field(strict=True, gt=0, le=315360000)] | None = None


class OfferParameters(ShopModel):
    allow_multiple: bool = Field(default=True, strict=True)


class Offer(ShopModel):
    item: Annotated[str, Field(min_length=1)]
    prices: Annotated[dict[Code, dict[str, Quantity]], Field(min_length=1)]
    conditions: Conditions = Field(default_factory=Conditions)
    parameters: OfferParameters = Field(default_factory=OfferParameters)
    stock: Limit | None = None
    per_user: Limit | None = None
    periods: dict[Period, PeriodLimit] = Field(default_factory=dict)
    starts_at: AwareDatetime | None = None
    ends_at: AwareDatetime | None = None

    @model_validator(mode='after')
    def validate_windows(self):
        if self.starts_at and self.ends_at and self.starts_at >= self.ends_at:
            raise ValueError('starts_at must precede ends_at')
        for period, limit in self.periods.items():
            if (period == 'custom') != (limit.seconds is not None):
                raise ValueError('seconds is required only for the custom period')
        return self


class Catalog(ShopModel):
    offers: dict[Code, Offer]

    @model_validator(mode='after')
    def validate_reserved_codes(self):
        if 'list' in self.offers:
            raise ValueError('list is reserved by the catalog endpoint')
        return self
