from app.validate.api.base import BaseAPIValidate
from app.validate.logic.setting import SettingGroupMetadata, SettingParametrMetadata


class SettingTypeMetadata(BaseAPIValidate):
    name: str
    description: str
    emodzi: str
    custom_emodzi_id: str | None = None


class AnswerSettingsMetadata(BaseAPIValidate):
    groups: dict[str, SettingGroupMetadata]
    types: dict[str, dict[str, SettingParametrMetadata]]
    type_info: dict[str, SettingTypeMetadata]


class AnswerSettingTypes(BaseAPIValidate):
    types: list[str]
    type_info: dict[str, SettingTypeMetadata]


class AnswerSettingGroups(BaseAPIValidate):
    groups: list[SettingGroupMetadata]


class AnswerSettingTypeMetadata(BaseAPIValidate):
    type: str
    type_info: SettingTypeMetadata
    groups: dict[str, SettingGroupMetadata]
    parametrs: dict[str, SettingParametrMetadata]


class AnswerSettingGroupMetadata(SettingGroupMetadata):
    parametrs: list[SettingParametrMetadata]
