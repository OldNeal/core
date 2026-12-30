from pydantic import Field

from app.validate.api.base import BaseAPIValidate


class GameAccount(BaseAPIValidate):
    id: int


class GameSessionCreate(BaseAPIValidate):
    chat_id: int = Field(ge=-(2**63), le=2**63 - 1)
    thread_id: int = Field(default=0, ge=0, le=2**63 - 1)
    game: str = Field(min_length=1)
    state: dict


class GameSessionUpdate(BaseAPIValidate):
    version: int = Field(gt=0, le=2**31 - 1)
    state: dict


class GameSession(GameSessionCreate):
    id: int
    version: int


class GameHeartbeat(BaseAPIValidate):
    instance: str = Field(min_length=1, max_length=128)


class GameHeartbeatResult(BaseAPIValidate):
    previous: int | None
