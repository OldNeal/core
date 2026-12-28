import re
from typing import ClassVar

import emoji
from pydantic import Field, ValidationInfo, field_validator, model_validator

from app.setting_metadata import SETTING_METADATA as _SETTING_METADATA
from app.validate.logic.setting import (
    BaseLogicValidate,
    OrganSettingValidate,
    SettingGroupMetadata,
    SettingGroupValidate,
    SettingParametrMetadata,
    SettingParametrValidate,
    SettingSubparameterValidate,
)
from app.exception.setting import (
    ChoisesValidateError,
    ParametrExistError,
    ParametrValidateError,
    RankValidateError,
)
from app.db.models.organ import OrganDB

SETTING_METADATA = {
    'type_info': {
        setting_type: _SETTING_METADATA['type_info'][setting_type]
        for setting_type in _SETTING_METADATA['types']
    },
    'groups': {
        tag: SettingGroupMetadata(tag=tag, **metadata).model_dump()
        for tag, metadata in _SETTING_METADATA['groups'].items()
    },
    'types': {
        setting_type: {
            tag: SettingParametrMetadata(
                tag=tag,
                type=setting_type,
                **metadata,
            ).model_dump()
            for tag, metadata in parameters.items()
        }
        for setting_type, parameters in _SETTING_METADATA['types'].items()
    },
}
PUBLIC_SETTING_METADATA = {
    **SETTING_METADATA,
    'types': {
        setting_type: {
            tag: {
                **metadata,
                'subparameters': [
                    item for item in metadata['subparameters'] or [] if not item['is_hidden']
                ] or None,
            }
            for tag, metadata in parameters.items()
            if not metadata['is_hidden']
        }
        for setting_type, parameters in SETTING_METADATA['types'].items()
    },
}


class BaseSetting(BaseLogicValidate):
    type: ClassVar[str] = ''
    MIN_RANK: ClassVar[int] = 0
    MAX_RANK: ClassVar[int] = 9

    def __init__(self, data: dict | None = None, **kwargs):
        super().__init__(**(data or {}), **kwargs)

    @model_validator(mode='before')
    @classmethod
    def _check_unknown_tags(cls, data):
        if isinstance(data, dict):
            valid = set(cls.model_fields)
            for tag in data:
                if tag not in valid:
                    raise ParametrExistError(parametr_tag=tag)
        return data

    @classmethod
    def _validate_bool(cls, value, info: ValidationInfo):
        if type(value) is not bool:
            raise ParametrValidateError(parametr_tag=info.field_name, value=value, parametr_type='bool-типа')
        return value

    @classmethod
    def _validate_str(cls, value, info: ValidationInfo):
        if value is None:
            return None
        if type(value) is not str:
            raise ParametrValidateError(parametr_tag=info.field_name, value=value, parametr_type='строкой')
        return value

    @classmethod
    def _validate_rank(cls, value, info: ValidationInfo):
        if type(value) is not int:
            raise ParametrValidateError(parametr_tag=info.field_name, value=value, parametr_type='числом')
        if not (cls.MIN_RANK <= value <= cls.MAX_RANK):
            raise RankValidateError(parametr_tag=info.field_name, value=value, max_rank=cls.MAX_RANK, min_rank=cls.MIN_RANK)
        return value

    @classmethod
    def _validate_rank_names(cls, value, info: ValidationInfo):
        if type(value) is not dict:
            raise ParametrValidateError(parametr_tag=info.field_name, value=value, parametr_type='словарем')
        for k, v in value.items():
            if type(k) is not str or not k.isdigit():
                raise ParametrValidateError(parametr_tag=info.field_name, value=value, parametr_type='числом')
            if not (cls.MIN_RANK <= int(k) <= cls.MAX_RANK):
                raise RankValidateError(parametr_tag=info.field_name, value=value, max_rank=cls.MAX_RANK, min_rank=cls.MIN_RANK)
            if type(v) is not str:
                raise ParametrValidateError(parametr_tag=info.field_name, value=value, parametr_type='строкой')
        return OrganDB.default_rank_name() | value

    @classmethod
    def _all_fields(cls) -> list[str]:
        return list(cls.model_fields)

    def _field_default(self, name: str):
        return type(self).model_fields[name].get_default(call_default_factory=True)

    def _field_meta(self, name: str) -> dict:
        return SETTING_METADATA['types'][self.type][name]

    def _is_default(self, name: str) -> bool:
        value = getattr(self, name)
        return value is None or value == self._field_default(name)

    def _group_fields(self, group: str) -> list[str]:
        return [
            name for name in SETTING_METADATA['types'][self.type]
            if name in self._all_fields() and self._field_meta(name)['group'] == group
        ]

    @property
    def values(self) -> dict:
        return self.model_dump()

    @property
    def public_values(self) -> dict:
        exclude = {
            name: True if metadata['is_hidden'] else self._hidden_subparameters(name)
            for name, metadata in SETTING_METADATA['types'][self.type].items()
        }
        return self.model_dump(exclude=exclude)

    def _hidden_subparameters(self, name: str) -> set[str]:
        return {
            item['tag'] for item in self._field_meta(name)['subparameters'] or [] if item['is_hidden']
        }

    @property
    def validate(self) -> OrganSettingValidate:
        groups = []
        metadata = PUBLIC_SETTING_METADATA['types'][self.type]
        for group, group_metadata in SETTING_METADATA['groups'].items():
            names = [name for name in self._group_fields(group) if name in metadata]
            if not names:
                continue
            groups.append(
                SettingGroupValidate(
                    **group_metadata,
                    parametrs=[
                        self._parameter_response(name, metadata[name])
                        for name in names
                    ],
                )
            )
        return OrganSettingValidate(groups=groups)

    def _parameter_response(self, name: str, metadata: dict) -> SettingParametrValidate:
        parameter_metadata = metadata.copy()
        subparameter_metadata = parameter_metadata.pop('subparameters', None)
        value = getattr(self, name)
        default_value = self._field_default(name)
        hidden = self._hidden_subparameters(name)
        if hidden:
            value = {key: item for key, item in value.items() if key not in hidden}
            default_value = {key: item for key, item in default_value.items() if key not in hidden}
        subparameters = None
        if subparameter_metadata:
            subparameters = [
                SettingSubparameterValidate(
                    **subparameter,
                    value=value.get(subparameter['tag'], subparameter['default_value']),
                    is_default_value=value.get(subparameter['tag'], subparameter['default_value'])
                    == subparameter['default_value'],
                )
                for subparameter in subparameter_metadata
            ]
        return SettingParametrValidate(
            **parameter_metadata,
            value=value,
            text_value=self._format_value(name, value, metadata),
            default_value=default_value,
            is_default_value=self._is_default(name),
            subparameters=subparameters,
        )

    def _format_value(self, name: str, value, metadata: dict) -> str:
        field_options = type(self).model_fields[name].json_schema_extra or {}
        value_format = field_options.get('value_format')
        if value_format == 'minutes':
            if value is None:
                return 'Общий таймер бота'
            if value == 0:
                return 'Выключено'
            return self._format_minutes(value)
        if value_format == 'rank':
            return 'По настройкам организации' if value is None else f'{value} ранг'
        if value_format == 'quest_warehouse' and value is None:
            return 'Самый старый склад'
        if value is None:
            return '❌'
        if isinstance(value, bool):
            return '✅ Да' if value else '❌ Нет'
        if metadata.get('value_type') == 'list':
            if value_format == 'achievement_count':
                return f"{len(value)} из {metadata['max_items']} достижений"
            return str(len(value))
        choices = metadata.get('choises') or {}
        return choices.get(str(value), str(value))

    @staticmethod
    def _format_minutes(value: int) -> str:
        parts = []
        units = (
            (1440, ('день', 'дня', 'дней')),
            (60, ('час', 'часа', 'часов')),
            (1, ('минута', 'минуты', 'минут')),
        )
        for size, forms in units:
            count, value = divmod(value, size)
            if count:
                if 11 <= count % 100 <= 14:
                    form = forms[2]
                elif count % 10 == 1:
                    form = forms[0]
                elif 2 <= count % 10 <= 4:
                    form = forms[1]
                else:
                    form = forms[2]
                parts.append(f'{count} {form}')
        return ' '.join(parts)

    def check_tag(self, data: dict) -> None:
        valid = set(self._all_fields())
        for tag in data:
            if tag not in valid:
                raise ParametrExistError(parametr_tag=tag)

    def is_editable(self, name: str) -> bool:
        metadata = self._field_meta(name)
        return metadata['is_redact'] and not metadata['is_hidden']

    @staticmethod
    def _validate_metadata_constraints(tag: str, value, metadata: dict) -> None:
        value_type = metadata.get('value_type') or metadata.get('type')
        if value_type == 'list':
            if not isinstance(value, list):
                raise ParametrValidateError(
                    parametr_tag=tag, value=value, parametr_type='списком',
                )
            minimum = metadata.get('min_items')
            maximum = metadata.get('max_items')
            if minimum is None:
                minimum = metadata.get('min_length')
            if maximum is None:
                maximum = metadata.get('max_length')
            if (minimum is not None and len(value) < minimum) or (
                maximum is not None and len(value) > maximum
            ):
                bounds = []
                if minimum is not None:
                    bounds.append(f'не менее {minimum}')
                if maximum is not None:
                    bounds.append(f'не более {maximum}')
                raise ParametrValidateError(
                    parametr_tag=tag, value=value,
                    parametr_type=f'списком с числом элементов {" и ".join(bounds)}',
                )
            item_types = {'str': str, 'int': int, 'float': float, 'bool': bool}
            item_type = metadata.get('item_type')
            if item_type is not None and any(type(item) is not item_types[item_type] for item in value):
                raise ParametrValidateError(
                    parametr_tag=tag, value=value,
                    parametr_type=f'списком с элементами типа {item_type}',
                )
            if metadata.get('unique_items') and any(item in value[:index] for index, item in enumerate(value)):
                raise ParametrValidateError(
                    parametr_tag=tag, value=value,
                    parametr_type='списком без повторяющихся элементов',
                )

        if value_type == 'str-int' and value is not None and (
            not isinstance(value, str) or re.fullmatch(r'[0-9]+', value) is None
        ):
            raise ParametrValidateError(
                parametr_tag=tag,
                value=value,
                parametr_type='строкой только из цифр',
            )

        allowed_values = metadata.get('allowed_values')
        if allowed_values is not None and any(
            item not in allowed_values for item in (value if value_type == 'list' else [value])
        ):
            raise ChoisesValidateError(
                parametr_tag=tag,
                value=value,
                parametr_type='значением из списка',
                choises=allowed_values,
            )

        if type(value) in (int, float):
            minimum = metadata.get('min_value')
            maximum = metadata.get('max_value')
            if (minimum is not None and value < minimum) or (
                maximum is not None and value > maximum
            ):
                raise ParametrValidateError(
                    parametr_tag=tag,
                    value=value,
                    parametr_type=f'числом от {minimum} до {maximum}',
                )

        if isinstance(value, str):
            minimum_length = metadata.get('min_length')
            maximum_length = metadata.get('max_length')
            if minimum_length is not None and len(value) < minimum_length:
                raise ParametrValidateError(
                    parametr_tag=tag,
                    value=value,
                    parametr_type=f'строкой длиной не менее {minimum_length}',
                )
            if maximum_length is not None and len(value) > maximum_length:
                raise ParametrValidateError(
                    parametr_tag=tag,
                    value=value,
                    parametr_type=f'строкой длиной не более {maximum_length}',
                )
            pattern = metadata.get('pattern')
            if pattern is not None and re.fullmatch(pattern, value) is None:
                raise ParametrValidateError(
                    parametr_tag=tag,
                    value=value,
                    parametr_type=f'строкой формата {pattern}',
                )

    def update(self, data: dict):
        self.check_tag(data)
        if self.type in {'user', 'organ', 'news_paper'} and 'emodzi' in data:
            value = data['emodzi']
            if value is not None and (not isinstance(value, str) or not emoji.is_emoji(value)):
                raise ParametrValidateError(
                    parametr_tag='emodzi', value=value, parametr_type='одним эмодзи',
                )
        current_values = {
            name: getattr(self, name)
            for name in self._all_fields()
        }
        updated_values = current_values | data
        for name, value in data.items():
            if isinstance(current_values[name], dict) and isinstance(value, dict):
                updated_values[name] = current_values[name] | value
        for name, value in updated_values.items():
            metadata = self._field_meta(name)
            self._validate_metadata_constraints(name, value, metadata)
            subparameters = {
                item['tag']: item
                for item in metadata.get('subparameters') or []
            }
            if isinstance(value, dict):
                for subtag, subvalue in value.items():
                    if subtag in subparameters:
                        self._validate_metadata_constraints(
                            f'{name}.{subtag}',
                            subvalue,
                            subparameters[subtag],
                        )
        updated_setting = type(self).model_validate(updated_values)
        for name in self._all_fields():
            setattr(self, name, getattr(updated_setting, name))
        return self

    def model_dump_db(self, is_default_value: bool = False) -> dict:
        return {
            name: getattr(self, name)
            for name in self._all_fields()
            if self._is_default(name) == is_default_value
        }

    def to_default(self, group: str | None = None) -> dict:
        if group is not None:
            if group not in SETTING_METADATA.get('groups'):
                raise ValueError(f'Unknown setting group: {group}')
            names = self._group_fields(group)
        else:
            names = self._all_fields()

        for name in names:
            if self._field_meta(name).get('resettable'):
                setattr(self, name, self._field_default(name))
        return self.model_dump_db()
