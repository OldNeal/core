import pytest

from app.exception.setting import ParametrValidateError
from app.logic.setting.newspaper import NewsPaperSetting
from app.logic.setting.organ import OrganSetting
from app.logic.setting.user import UserSetting


@pytest.mark.parametrize('setting_class', [UserSetting, OrganSetting, NewsPaperSetting])
def test_custom_emoji_id_settings(setting_class):
    setting = setting_class()
    metadata = setting._field_meta('custom_emodzi_id')
    assert metadata['value_type'] == 'str-int'
    assert metadata['min_length'] == 1

    setting.update({'custom_emodzi_id': '1234567890123456789'})
    assert setting.custom_emodzi_id == '1234567890123456789'

    for invalid in ('', ' ', '12a', '-1', 123):
        with pytest.raises(ParametrValidateError):
            setting.update({'custom_emodzi_id': invalid})

    setting.update({'custom_emodzi_id': None})
    assert setting.custom_emodzi_id is None
    setting.update({'emodzi': '😀'})


@pytest.mark.parametrize('setting_class', [UserSetting, OrganSetting, NewsPaperSetting])
def test_one_emoji_setting(setting_class):
    setting = setting_class()
    for valid in ('😀', '🏛️', '👍🏽', '🇷🇺', '👨‍👩‍👧‍👦', '1️⃣'):
        setting.update({'emodzi': valid})
        assert setting.emodzi == valid

    for invalid in ('', ' ', 'a', '😀😀', '😀a', 123):
        with pytest.raises(ParametrValidateError):
            setting.update({'emodzi': invalid})

    setting.update({'emodzi': None})
    assert setting.emodzi is None
