from pydantic import Field, field_validator

from app.validate.api.base import BaseAPIValidate


class GameAccount(BaseAPIValidate):
    id: int


class GameSessionData(BaseAPIValidate):
    chat_id: int = Field(ge=-(2**63), le=2**63 - 1)
    thread_id: int = Field(default=0, ge=0, le=2**63 - 1)
    game: str = Field(min_length=1)
    state: dict


class GameSessionCreate(GameSessionData):
    @field_validator('state')
    @classmethod
    def validate_lobby_start(cls, state: dict) -> dict:
        if state.get('status') == 'lobby' and 'phase_started' in state and type(state['phase_started']) is not int:
            raise ValueError('phase_started должен быть целым числом')
        return state


class GameSessionUpdate(BaseAPIValidate):
    version: int = Field(gt=0, le=2**31 - 1)
    state: dict


class GameSession(GameSessionData):
    id: int
    version: int


class GameHeartbeat(BaseAPIValidate):
    instance: str = Field(min_length=1, max_length=128)


class GameHeartbeatResult(BaseAPIValidate):
    previous: int | None
