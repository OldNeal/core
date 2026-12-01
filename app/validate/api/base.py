from pydantic import BaseModel, ConfigDict, Field, field_validator
from app.db.models.main import ChatDB, UserDB
from datetime import datetime, timedelta
from typing import Literal, Any

class BaseAPIValidate(BaseModel):
    model_config = ConfigDict(from_attributes=True, arbitrary_types_allowed=True)

class BaseBody(BaseAPIValidate):
    tg_id: int

class TelegramBody(BaseBody):
    username: str | None = None
    fullname: str | None = None

    @property
    def name(self):
        return self.fullname or self.username

class TelegramChatBody(TelegramBody):
    tg_id: int = Field(ge=-(2**63), le=2**63 - 1)
    type: str
    fullname: str

ChatSettingEditorRole = Literal['owner', 'admin', 'member']


class ChatSettingValues(BaseAPIValidate):
    redact_setting: ChatSettingEditorRole = 'admin'
    auto_delete_messages: bool = False
    message_ttl_minutes: int | None = Field(default=None, ge=0, le=1440)

class AnswerChatBody(BaseAPIValidate):
    chat_id: int
    owner_id: int | None = None
    is_ban: bool
    telegram: TelegramChatBody | None = None
    settings: ChatSettingValues

    @classmethod
    def from_chat(cls, chat: ChatDB, telegram: TelegramChatBody | None = None):
        if telegram is None and chat.tg_chat is not None:
            telegram = TelegramChatBody.model_validate(chat.tg_chat)
        return cls(
            chat_id=chat.id,
            owner_id=chat.owner_id,
            is_ban=chat.is_ban,
            telegram=telegram,
            settings=ChatSettingValues.model_validate(chat.setting or {}),
        )

class UserSettingValidate(BaseAPIValidate):
    hidden_top: bool 
    get_notify: bool 
    notify_activity_points: bool = True
    notify_item_give: bool = True
    notify_item_take: bool = True
    notify_item_transfer: bool = True
    notify_organ: bool = True
    notify_platform: str
    notify_type: str
    use_ephemeral_message: bool
    use_rich_message: bool = True

    is_ephemeral: bool = False
    is_send_to_private: bool = False    

class AnswerUserBody(BaseAPIValidate):
    user_id: int
    name: str | None = None
    emodzi: str | None = None
    custom_emodzi_id: str | None = None
    description: str | None = None
    setting: UserSettingValidate

    telegram: TelegramBody | None = None

class QueryBody(BaseAPIValidate):
    user_id: int
    is_admin: bool = False

class QueryUserUpdate(QueryBody):
    telegram: TelegramBody | None = None

class AnswerBaseBody(BaseAPIValidate):
    pass

class AnswerBody(AnswerBaseBody):
    user: AnswerUserBody
    purpose: AnswerUserBody | None = None
    chat: AnswerChatBody | None = None

class BeyonderInfo(AnswerBaseBody):
    path_name: str | None = None
    seq: int | None = None
    seq_name: str | None = None
    emodzi: str | None = None
    custom_emodzi_id: str | None = None

class MemberInfo(AnswerBaseBody):
    titul: str | None = None
    organ_name: str | None = None
    organ_id: int | None = None
    rank: int | None = None
    rank_name: str | None = None
    login_at: str | None = None

class ReaderInfo(AnswerBaseBody):
    news_paper_name: str | None = None
    news_paper_id: int | None = None
    rank: int | None = None
    rank_name: str | None = None

class AnswerBaseInfo(AnswerBody):
    beyonder: BeyonderInfo | None = None
    member: MemberInfo | None = None

    def to_query(self, data: UserDB, beyonder: bool = True, member: bool = True):
        if data:
            if data.beyonder and beyonder:
                self.beyonder = BeyonderInfo(
                    path_name = data.beyonder.seq.path.god.name,
                    seq = data.beyonder.seq_number,
                    seq_name = data.beyonder.seq_name,
                    emodzi=data.beyonder.emodzi, 
                    custom_emodzi_id=data.beyonder.custom_emodzi_id
                )
            if data.member and member:
                self.member = MemberInfo(
                    titul = data.member.titul,
                    organ_name = data.member.organ.name,
                    rank = data.member.rank,
                    rank_name = data.member.organ.rank_names.get(data.member.rank, 'Участник'),
                    login_at=data.member.created_at.isoformat()
                )
        return self

class ForButtons(AnswerBaseBody):
    is_member: bool = False
    is_reader: bool = False
    organ_id: int | None = None
    news_paper_id: int | None = None

    is_redact_setting: bool = False
    is_redact_rank: bool = False
    is_redact_titul: bool = False
    is_kick: bool = False
    is_capture: bool = False
    is_give: bool = False
    is_news: bool = False
    is_delete: bool = False
    
class AnswerMain(AnswerBaseBody):
    message: str
    version: str

class AnswerLogFileNames(AnswerBaseBody):
    names: list[str]

class Page(BaseAPIValidate):
    number: int
    max: int

class AnswerUsersBody(AnswerBaseBody):
    search_value: str | int | None = None
    users: list[AnswerUserBody]
    page: Page | None = None
    count: int = 0

class ActivityPoints(AnswerBody):
    activity_points: int = 0
    
class AnswerActivityPoints(ActivityPoints):
    get_activity_points: int = 0

class AnswerActivityPointsLimitReset(ActivityPoints):
    pass

class AnswerActivityPointsGlobalLimitReset(AnswerBaseBody):
    deleted: int = 0

class AnswerActivityPointsLimit(AnswerBody):
    used: int = 0
    limit: int = 0
    remaining: int = 0
    ttl: int = 0
    points_per_message: int = 0
