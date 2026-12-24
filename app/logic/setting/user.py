from pydantic import Field, ValidationInfo, field_validator, model_validator, computed_field

from app.db.models.organ import OrganDB
from app.logic.setting.base import BaseSetting, BaseLogicValidate
from app.validate.api.base import UserNameSource, UserSettingValidate
from app.exception.setting import ChoisesValidateError

NOTIFY_PLATFORMS = {
    'auto': 'Все подключённые платформы',
    'telegram': 'Telegram',
    'discord': 'Discord',
    'both': 'Telegram и Discord',
}
NOTIFY_BATCH_INTERVALS = {
    'off': 'Отдельными сообщениями',
    '5': 'Каждые 5 минут',
    '15': 'Каждые 15 минут',
    '30': 'Каждые 30 минут',
    '60': 'Каждый час',
}
NOTIFY_TYPES = {
    'ephemeral_message':'Эфимерное сообщение',
    'private_chat':'В личный чат с ботом'
    }

class UserSetting(BaseSetting):
    type = 'user'

    hidden_top: bool = Field(default=False, json_schema_extra={'group': 'privacy'})
    get_notify: bool = Field(default=True, json_schema_extra={'group': 'notifications'})
    notify_activity_points: bool = Field(default=False, json_schema_extra={'group': 'notifications'})
    notify_limits: bool = Field(default=True, json_schema_extra={'group': 'notifications'})
    notify_achievement: bool = Field(default=True, json_schema_extra={'group': 'notifications'})
    notify_madness_warning: bool = Field(default=True, json_schema_extra={'group': 'notifications'})
    notify_madness_threshold: bool = Field(default=True, json_schema_extra={'group': 'notifications'})
    notify_madness_protection_end: bool = Field(default=True, json_schema_extra={'group': 'notifications'})
    notify_madness_loss: bool = Field(default=True, json_schema_extra={'group': 'notifications'})
    notify_item_give: bool = Field(default=True, json_schema_extra={'group': 'notifications'})
    notify_item_take: bool = Field(default=True, json_schema_extra={'group': 'notifications'})
    notify_item_transfer: bool = Field(default=True, json_schema_extra={'group': 'notifications'})
    notify_organ: bool = Field(default=True, json_schema_extra={'group': 'notifications'})
    block_account_link_codes: bool = Field(default=False, json_schema_extra={'group': 'main'})
    notify_platform: str = Field(default='auto', json_schema_extra={'group': 'notifications', 'choises': NOTIFY_PLATFORMS})
    notify_batch_interval: str = Field(default='off', json_schema_extra={'group': 'notifications', 'choises': NOTIFY_BATCH_INTERVALS})
    notify_type: str = Field(default=list(NOTIFY_TYPES)[0], json_schema_extra={'group': 'notifications', 'choises':NOTIFY_TYPES})
    use_telegram_features: bool = Field(default=True, json_schema_extra={'group': 'main'})
    use_ephemeral_message: bool = Field(default=True, json_schema_extra={'group': 'main'})
    use_rich_message: bool = Field(default=True, json_schema_extra={'group': 'main'})
    use_discord_ephemeral_message: bool = Field(default=True, json_schema_extra={'group': 'main'})

    name: str | None = Field(default=None, json_schema_extra={'group': 'appearance', 'resettable': True})
    name_source: UserNameSource = Field(
        default='telegram', json_schema_extra={'group': 'appearance', 'resettable': True},
    )
    emodzi: str | None = Field(default=None, json_schema_extra={'group': 'appearance', 'resettable': True})
    custom_emodzi_id: str | None = Field(default=None, json_schema_extra={'group': 'appearance', 'resettable': True})
    description: str | None = Field(default=None, json_schema_extra={'group': 'appearance', 'resettable': True})
    displayed_achievements: list[str] = Field(
        default_factory=list, json_schema_extra={'value_format': 'achievement_count'},
    )

    @computed_field
    @property
    def is_ephemeral(self) -> bool:
        return self.notify_type == list(NOTIFY_TYPES)[0]

    @computed_field
    @property
    def is_send_to_private(self) -> bool:
        return self.notify_type == list(NOTIFY_TYPES)[0]


    @field_validator(
        'hidden_top', 'get_notify', 'notify_activity_points', 'notify_limits', 'notify_item_give',
        'notify_achievement',
        'notify_madness_warning', 'notify_madness_threshold', 'notify_madness_protection_end', 'notify_madness_loss',
        'notify_item_take', 'notify_item_transfer', 'notify_organ', 'block_account_link_codes',
        'use_telegram_features', 'use_ephemeral_message', 'use_rich_message',
        'use_discord_ephemeral_message', mode='before'
    )
    @classmethod
    def _validate_bool_fields(cls, value, info: ValidationInfo):
        return cls._validate_bool(value, info)

    @field_validator('notify_platform', mode='before')
    @classmethod
    def _validate_notify_platform(cls, value, info: ValidationInfo):
        value = cls._validate_str(value, info).lower()
        if value not in NOTIFY_PLATFORMS.keys():
            raise ChoisesValidateError(choises=NOTIFY_PLATFORMS.keys())
        return value

    @field_validator('notify_batch_interval', mode='before')
    @classmethod
    def _validate_notify_batch_interval(cls, value, info: ValidationInfo):
        value = cls._validate_str(value, info)
        if value not in NOTIFY_BATCH_INTERVALS:
            raise ChoisesValidateError(choises=NOTIFY_BATCH_INTERVALS.keys())
        return value

    @field_validator('notify_type', mode='before')
    @classmethod
    def _validate_notify_type(cls, value, info: ValidationInfo):
        value = cls._validate_str(value, info).lower()
        if value not in NOTIFY_TYPES.keys():
            raise ChoisesValidateError(choises=NOTIFY_TYPES.keys())
        return value

    @field_validator('name', 'emodzi', 'custom_emodzi_id', 'description', mode='before')
    @classmethod
    def _validate_str_appearance_fields(cls, value, info: ValidationInfo):
        return cls._validate_str(value, info)

    @field_validator('name_source', mode='before')
    @classmethod
    def _validate_name_source(cls, value, info: ValidationInfo):
        return cls._validate_str(value, info)

    def model_dump_response(self):
        settings = UserSettingValidate.model_validate(self)
        if not self.use_telegram_features:
            settings.use_ephemeral_message = False
            settings.use_rich_message = False
        return settings
