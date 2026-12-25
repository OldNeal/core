from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.validate.api.beyonder import AnswerMeditation, AnswerStudyMethodAction
from app.validate.api.buff import BuffGrantInfo
from app.validate.api.item import AnswerItemChange, QueryItemUse


class QueryAction(BaseModel):
    model_config = ConfigDict(extra='forbid')

    code: str = Field(min_length=1, max_length=100)
    points: int | None = Field(default=None, strict=True, ge=0)
    item: QueryItemUse | None = None


class ActionInfo(BaseModel):
    code: str
    source: Literal['default', 'ability', 'item']
    name: str
    description: str
    available: bool
    reason: str | None = None
    price: int | None = None
    min_points: int | None = None
    item_id: int | None = None
    stack_id: int | None = None
    quantity: int | None = None
    arguments: dict = Field(default_factory=dict)


class AnswerAbilityBuff(BaseModel):
    buff: BuffGrantInfo
    spent: int
    activity_points: int


class AnswerAction(BaseModel):
    code: str
    source: Literal['default', 'ability', 'item']
    result: AnswerMeditation | AnswerStudyMethodAction | AnswerItemChange | AnswerAbilityBuff
