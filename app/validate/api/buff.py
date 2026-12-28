from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field, field_validator, model_validator

Scope = Literal['personal', 'organization', 'chat', 'server', 'global']

class BuffGrantInput(BaseModel):
    definition: str = Field(min_length=1, max_length=100)
    scope: Scope
    target_id: int | None = Field(default=None, gt=0, le=2_147_483_647)
    source: str = Field(min_length=1, max_length=200)
    magnitude: float | None = Field(default=None, allow_inf_nan=False)
    duration_seconds: int | None = Field(default=None, gt=0, le=3153600000)
    uses: int | None = Field(default=None, gt=0, le=2_147_483_647)

    @field_validator('magnitude')
    @classmethod
    def nonzero_magnitude(cls, value):
        if value == 0:
            raise ValueError('Величина эффекта должна быть ненулевой')
        return value

    @model_validator(mode='after')
    def valid_target(self):
        if (self.scope == 'global') != (self.target_id is None):
            raise ValueError('Для глобального эффекта ID не нужен, для остальных обязателен')
        if self.uses is not None and self.scope != 'personal':
            raise ValueError('Число применений доступно только для личных эффектов')
        return self

class BuffSource(BaseModel):
    scope: Literal['personal', 'organization', 'chat', 'global', 'system']
    source: str
    source_description: str | None = None
    bonus: str
    expires_at: datetime | None
    remaining_uses: int | None
    status: str

class BuffInfo(BaseModel):
    definition: str
    name: str
    description: str
    kind: Literal['buff', 'debuff']
    condition: str | None
    bonus: str
    sources: list[BuffSource]

class BuffPage(BaseModel):
    page: int
    pages: int
    items: list[BuffInfo]

class BuffGrantInfo(BaseModel):
    id: int
    definition: str
    scope: Scope
    target_id: int | None
    source: str
    magnitude: float
    expires_at: datetime | None
    remaining_uses: int | None
    revoked_at: datetime | None
    actor_id: int | None
    status: str

class BuffGrantPage(BaseModel):
    page: int
    pages: int
    items: list[BuffGrantInfo]


class BuffCatalogInfo(BaseModel):
    definition: str
    name: str
    kind: Literal['buff', 'debuff']
    description: str
    condition: str | None = None
    default_bonus: str
    scopes: list[Scope] | None = None
