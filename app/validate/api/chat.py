from pydantic import Field

from app.validate.api.base import AnswerChatBody, BaseAPIValidate, TelegramChatBody
from app.validate.logic.setting import OrganSettingValidate


class QueryChatUpdate(BaseAPIValidate):
    telegram: TelegramChatBody
    owner_id: int | None = Field(default=None, gt=0, le=2_147_483_647, description='Внутренний ID владельца (UserDB.id)')


class AnswerChatSetting(BaseAPIValidate):
    chat: AnswerChatBody
    settings: OrganSettingValidate


class AnswerChatSettingValues(BaseAPIValidate):
    chat: AnswerChatBody
    values: dict


class QueryChatSetting(BaseAPIValidate):
    parametrs: dict


class ChatSettingDefault(BaseAPIValidate):
    parametr: str | None = None
    group: str | None = None
    is_all: bool = False


class QueryChatSettingDefault(BaseAPIValidate):
    to_default: ChatSettingDefault
