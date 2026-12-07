from pydantic import Field, ValidationInfo, field_validator

from app.exception.setting import ParametrValidateError
from app.logic.setting.base import BaseSetting
from app.validate.api.base import ChatSettingEditorRole


class ChatSetting(BaseSetting):
    type = 'chat'

    redact_setting: ChatSettingEditorRole = Field(default='admin', json_schema_extra={'group': 'permission'})
    auto_delete_messages: bool = Field(default=False, json_schema_extra={'group': 'main'})
    message_ttl_minutes: int | None = Field(
        default=None, ge=0, le=1440, json_schema_extra={'group': 'main', 'value_format': 'minutes'},
    )

    @field_validator('auto_delete_messages', mode='before')
    @classmethod
    def validate_auto_delete_messages(cls, value, info: ValidationInfo):
        return cls._validate_bool(value, info)

    @field_validator('message_ttl_minutes', mode='before')
    @classmethod
    def validate_message_ttl_minutes(cls, value, info: ValidationInfo):
        if value is not None and type(value) is not int:
            raise ParametrValidateError(
                parametr_tag=info.field_name, value=value, parametr_type='целым числом или null',
            )
        return value
