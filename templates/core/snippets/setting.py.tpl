from pydantic import Field, ValidationInfo, field_validator

from app.logic.setting.base import BaseSetting


class SampleSetting(BaseSetting):
    type = 'sample'

    enabled: bool = Field(default=True, json_schema_extra={'group': 'main'})

    @field_validator('enabled', mode='before')
    @classmethod
    def validate_enabled(cls, value, info: ValidationInfo):
        return cls._validate_bool(value, info)
