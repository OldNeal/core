from pydantic import Field, ValidationInfo, field_validator

from app.db.models.organ import DEFAULT_WAREHOUSE_NAME, OrganDB
from app.exception.setting import ParametrValidateError
from app.logic.setting.base import BaseSetting

WAREHOUSE_PERMISSION_TAGS = frozenset({
    'warehouse_view', 'warehouse_deposit', 'warehouse_withdraw', 'warehouse_manage',
})
OWNER_MANAGED_PERMISSION_TAGS = WAREHOUSE_PERMISSION_TAGS | {
    'send_announcement', 'view_full_chronicle', 'quest_warehouse_id',
}

class OrganSetting(BaseSetting):
    type = 'organ'
    MIN_RANK = 0
    MAX_RANK = 9

    hidden: bool = Field(default=False, json_schema_extra={'group': 'main'})
    quest_warehouse_id: int | None = Field(
        default=None, json_schema_extra={'group': 'main', 'resettable': True, 'value_format': 'quest_warehouse'},
    )
    closen: bool = Field(default=False, json_schema_extra={'group': 'main'})
    start_rank: int = Field(default=9, json_schema_extra={'value_format': 'rank', 'group': 'main'})
    invitations_enabled: bool = Field(default=True, json_schema_extra={'group': 'main', 'resettable': True})
    invitation_ttl_minutes: int = Field(
        default=1440, ge=1, le=10080, json_schema_extra={'value_format': 'minutes', 'group': 'main', 'resettable': True},
    )
    applications_enabled: bool = Field(default=True, json_schema_extra={'group': 'main', 'resettable': True})
    application_ttl_minutes: int = Field(
        default=1440, ge=1, le=10080, json_schema_extra={'value_format': 'minutes', 'group': 'main', 'resettable': True},
    )

    name: str | None = Field(default=None, json_schema_extra={'group': 'appearance', 'resettable': True})
    emodzi: str | None = Field(default=None, json_schema_extra={'group': 'appearance', 'resettable': True})
    custom_emodzi_id: str | None = Field(default=None, json_schema_extra={'group': 'appearance', 'resettable': True})
    description: str | None = Field(default=None, json_schema_extra={'group': 'appearance', 'resettable': True})
    rank_names: dict[str, str] = Field(default_factory=OrganDB.default_rank_name, json_schema_extra={'group': 'appearance'})

    redact_rank: int = Field(default=0, json_schema_extra={'value_format': 'rank', 'group': 'permission'})
    redact_titul: int = Field(default=0, json_schema_extra={'value_format': 'rank', 'group': 'permission'})
    kick: int = Field(default=0, json_schema_extra={'value_format': 'rank', 'group': 'permission'})
    redact_setting: int = Field(default=0, json_schema_extra={'value_format': 'rank', 'group': 'permission'})
    invite: int = Field(default=0, json_schema_extra={'value_format': 'rank', 'group': 'permission', 'resettable': True})
    send_announcement: int = Field(default=0, json_schema_extra={'value_format': 'rank', 'group': 'permission', 'resettable': True})
    view_full_chronicle: int = Field(default=0, json_schema_extra={'value_format': 'rank', 'group': 'permission', 'resettable': True})
    warehouse_view: int = Field(default=9, json_schema_extra={'value_format': 'rank', 'group': 'permission', 'resettable': True})
    warehouse_deposit: int = Field(default=0, json_schema_extra={'value_format': 'rank', 'group': 'permission', 'resettable': True})
    warehouse_withdraw: int = Field(default=0, json_schema_extra={'value_format': 'rank', 'group': 'permission', 'resettable': True})
    warehouse_manage: int = Field(default=0, json_schema_extra={'value_format': 'rank', 'group': 'permission', 'resettable': True})

    @field_validator('quest_warehouse_id', mode='before')
    @classmethod
    def _validate_quest_warehouse(cls, value, info: ValidationInfo):
        if value is not None and (type(value) is not int or not 1 <= value <= 2_147_483_647):
            raise ParametrValidateError(parametr_tag=info.field_name, value=value, parametr_type='ID склада или null')
        return value

    @field_validator('hidden', 'closen', 'invitations_enabled', 'applications_enabled', mode='before')
    @classmethod
    def _validate_bool_fields(cls, value, info: ValidationInfo):
        return cls._validate_bool(value, info)

    @field_validator(
        'start_rank', 'redact_rank', 'redact_titul', 'kick', 'redact_setting', 'invite', 'send_announcement', 'view_full_chronicle',
        'warehouse_view', 'warehouse_deposit', 'warehouse_withdraw', 'warehouse_manage', mode='before',
    )
    @classmethod
    def _validate_rank_fields(cls, value, info: ValidationInfo):
        return cls._validate_rank(value, info)

    @field_validator('invitation_ttl_minutes', 'application_ttl_minutes', mode='before')
    @classmethod
    def _validate_ttl(cls, value, info: ValidationInfo):
        if type(value) is not int:
            raise ParametrValidateError(parametr_tag=info.field_name, value=value, parametr_type='целым числом')
        return value

    @field_validator('name', 'emodzi', 'custom_emodzi_id', 'description', mode='before')
    @classmethod
    def _validate_str_fields(cls, value, info: ValidationInfo):
        return cls._validate_str(value, info)

    @field_validator('rank_names', mode='before')
    @classmethod
    def _validate_rank_names_field(cls, value, info: ValidationInfo):
        return cls._validate_rank_names(value, info)


class WarehouseSetting(BaseSetting):
    type = 'warehouse'

    name: str = DEFAULT_WAREHOUSE_NAME
    description: str | None = None
    view: int | None = Field(default=None, json_schema_extra={'value_format': 'rank'})
    deposit: int | None = Field(default=None, json_schema_extra={'value_format': 'rank'})
    withdraw: int | None = Field(default=None, json_schema_extra={'value_format': 'rank'})

    @field_validator('name', mode='before')
    @classmethod
    def _validate_name(cls, value, info: ValidationInfo) -> str:
        name = cls._validate_str(value, info)
        if name is None or not 1 <= len(name.strip()) <= 50:
            raise ParametrValidateError(
                parametr_tag=info.field_name, value=value, parametr_type='названием длиной от 1 до 50 символов',
            )
        return name.strip()

    @field_validator('description', mode='before')
    @classmethod
    def _validate_description(cls, value, info: ValidationInfo):
        return cls._validate_str(value, info)

    @field_validator('view', 'deposit', 'withdraw', mode='before')
    @classmethod
    def _validate_access_rank(cls, value, info: ValidationInfo):
        return None if value is None else cls._validate_rank(value, info)

