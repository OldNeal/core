from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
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


class ChatSettingValidate(BaseAPIValidate):
    redact_setting: ChatSettingEditorRole = 'admin'
    auto_delete_messages: bool = False
    message_ttl_minutes: int | None = Field(default=None, ge=0, le=1440)

class AnswerChatBody(BaseAPIValidate):
    chat_id: int
    owner_id: int | None = None
    is_ban: bool
    telegram: TelegramChatBody | None = None
    settings: ChatSettingValidate

    @classmethod
    def from_chat(cls, chat: ChatDB, telegram: TelegramChatBody | None = None):
        if telegram is None and chat.tg_chat is not None:
            telegram = TelegramChatBody.model_validate(chat.tg_chat)
        return cls(
            chat_id=chat.id,
            owner_id=chat.owner_id,
            is_ban=chat.is_ban,
            telegram=telegram,
            settings=ChatSettingValidate.model_validate(chat.setting or {}),
        )

class DiscordBody(BaseAPIValidate):
    ds_id: int = Field(gt=0, le=2**63 - 1)
    username: str = Field(min_length=1)
    global_name: str | None = None


class DiscordServerBody(BaseAPIValidate):
    ds_id: int = Field(gt=0, le=2**63 - 1)
    name: str = Field(min_length=1)


class QueryDiscordServerUpdate(BaseAPIValidate):
    discord: DiscordServerBody


class AnswerDiscordServerBody(BaseAPIValidate):
    server_id: int
    discord: DiscordServerBody


UserNameSource = Literal['telegram', 'discord']


class UserSettingValidate(BaseAPIValidate):
    name_source: UserNameSource = 'telegram'
    get_notify: bool
    notify_activity_points: bool = True
    notify_limits: bool = True
    notify_achievement: bool = True
    notify_madness_warning: bool = True
    notify_madness_threshold: bool = True
    notify_madness_protection_end: bool = True
    notify_madness_loss: bool = True
    notify_item_give: bool = True
    notify_item_take: bool = True
    notify_item_transfer: bool = True
    notify_organ: bool = True
    block_account_link_codes: bool = False
    notify_platform: str
    notify_batch_interval: str = 'off'
    use_telegram_features: bool = True
    use_ephemeral_message: bool
    use_rich_message: bool = True
    use_discord_ephemeral_message: bool = True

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
    discord: DiscordBody | None = None

class QueryUserUpdate(BaseAPIValidate):
    platform: str
    telegram: TelegramBody | None = None
    discord: DiscordBody | None = None

    @model_validator(mode='after')
    def validate_platform(self):
        if self.telegram is not None and self.discord is not None:
            raise ValueError('Укажите только одну платформу: Telegram или Discord')
        return self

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
    is_beyonder: bool = False
    path_id: int | None = None
    can_upseq: bool = False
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
    is_invite: bool = False
    is_organ_invitation_list: bool = False
    is_join_organ: bool | None = None
    is_apply: bool = False
    is_review_application: bool = False
    is_send_announcement: bool = False
    is_manage_warehouse: bool = False
    is_manage_warehouse_access: bool = False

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
