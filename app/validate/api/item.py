from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, JsonValue, StringConstraints

from app.constants import MAX_STACK_QUANTITY
from app.validate.api.base import (
    AnswerBaseBody,
    AnswerBody,
    BaseAPIValidate,
    Page,
)


class QueryItemChange(BaseAPIValidate):
    purpose_user_id: int
    item_id: int
    quantity: int = Field(default=1, gt=0)


class QueryItemTransfer(BaseAPIValidate):
    purpose_user_id: int = Field(gt=0, le=2_147_483_647)
    item_id: int = Field(gt=0, le=2_147_483_647)
    quantity: int = Field(default=1, gt=0, le=MAX_STACK_QUANTITY)


class InventoryStackInfo(BaseAPIValidate):
    id: int
    quantity: int
    data: dict


class QueryItemUse(BaseAPIValidate):
    action: str | None = Field(default=None, min_length=1)
    purpose_user_id: int | None = Field(default=None, gt=0, le=MAX_STACK_QUANTITY)
    item_id: int = Field(gt=0, le=MAX_STACK_QUANTITY)
    stack_id: int = Field(gt=0, le=MAX_STACK_QUANTITY)
    quantity: int = Field(default=1, strict=True, gt=0, le=MAX_STACK_QUANTITY)
    arguments: dict[str, JsonValue] = Field(default_factory=dict)


class SendNotificationArguments(BaseAPIValidate):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


class ItemParameters(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)

    transferable: bool = True
    player_transfer_allowed: bool = True
    usable: bool = True
    consumable: bool = True
    stackable: bool = True
    cooldown_seconds: int = Field(default=0, ge=0, le=2_147_483_647)
    warehouse_deposit_allowed: bool = True
    promocode_allowed: bool = True


class ItemInfo(BaseAPIValidate):
    item_id: int
    name: str
    tag: str
    hash: str
    description: str | None = None
    emodzi: str | None = None
    custom_emodzi_id: str | None = None
    data: dict
    actions: dict
    parameters: ItemParameters = Field(default_factory=ItemParameters)
    quantity: int | None = None
    stacks: list[InventoryStackInfo] | None = None


class AnswerItems(AnswerBaseBody):
    items: list[ItemInfo]
    page: Page | None = None
    count: int = 0


class AnswerInventory(AnswerBody):
    items: list[ItemInfo]
    page: Page | None = None
    count: int = 0


class AnswerItemChange(AnswerBody):
    item: ItemInfo
