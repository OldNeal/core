from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, SecretStr, field_validator, model_validator

from app.validate.api.base import BaseAPIValidate


AccountLinkPlatform = Literal['telegram', 'discord']
LinkStatus = Literal['delivering', 'pending', 'discord_confirmed', 'telegram_confirmed', 'completed', 'locked', 'cancelled', 'declined', 'delivery_failed']
PlatformId = Annotated[int, Field(gt=0, le=2**63 - 1)]


class CreateAccountLink(BaseAPIValidate):
    discord_id: PlatformId | None = None
    telegram_id: PlatformId | None = None

    @model_validator(mode='after')
    def require_one_recipient(self):
        if (self.discord_id is None) == (self.telegram_id is None):
            raise ValueError('Укажите один ID получателя')
        return self


class ConfirmDiscordAccountLink(BaseAPIValidate):
    accept_deletion: Literal[True]
    code: SecretStr | None = Field(
        default=None, min_length=8, max_length=8, json_schema_extra={'pattern': '^[0-9]{8}$'},
    )

    @field_validator('accept_deletion', mode='before')
    @classmethod
    def require_explicit_consent(cls, value):
        if value is not True:
            raise ValueError('Необходимо согласие на удаление прежнего аккаунта')
        return value

    @field_validator('code')
    @classmethod
    def validate_code(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None:
            return None
        code = value.get_secret_value()
        if not (code.isascii() and code.isdecimal()):
            raise ValueError('Введите восемь цифр из сообщения бота')
        return value


class ConfirmTelegramAccountLink(ConfirmDiscordAccountLink):
    pass


class AccountLinkResponse(BaseAPIValidate):
    request_id: UUID
    status: LinkStatus
    expires_at: datetime
    initiator_platform: AccountLinkPlatform
    initiator_user_id: int
    recipient_user_id: int


class CurrentAccountLink(BaseAPIValidate):
    request: AccountLinkResponse | None = None
