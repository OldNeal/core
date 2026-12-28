from datetime import date
from typing import Annotated
from uuid import UUID

from pydantic import Field, StringConstraints, model_validator

from app.validate.api.base import datetime, Literal, BaseAPIValidate, Any, AnswerBody, AnswerBaseBody, MemberInfo, UserDB, ForButtons, Page
from app.validate.api.base import AnswerUserBody
from app.constants import MAX_STACK_QUANTITY
from app.validate.api.item import ItemInfo
from app.validate.logic.setting import OrganSettingValidate

class AnswerOrganInfoBase(AnswerBaseBody):
    id: int
    name: str

class AnswerMemberInfo(AnswerBody):
    member: MemberInfo | None = None
    for_buttons: ForButtons | None = None

class OrganInfo(AnswerOrganInfoBase):
    owner: AnswerMemberInfo | None = None
    emodzi: str | None = None
    custom_emodzi_id: str | None = None
    member_counts: int = 0
    created_at: str

class AnswerOrganInfo(AnswerBody):
    organ: OrganInfo
    for_buttons: ForButtons | None = None


class QueryOrganAnnouncement(BaseAPIValidate):
    text: Annotated[str, StringConstraints(strip_whitespace=True)] = Field(min_length=1, max_length=700)


class AnswerOrganAnnouncementAccess(AnswerBaseBody):
    can_send: bool


class AnswerOrganAnnouncement(AnswerBaseBody):
    queued_recipients: int


OrganEventType = Literal[
    'organ_created', 'organ_deleted',
    'member_joined', 'member_left', 'member_kicked', 'member_account_removed',
    'rank_changed', 'title_changed', 'leadership_claimed', 'leadership_transferred',
    'settings_changed', 'settings_reset',
    'invitation_created', 'invitation_accepted', 'invitation_declined', 'invitation_revoked',
    'application_created', 'application_accepted', 'application_declined', 'application_withdrawn',
]


class OrganEvent(BaseAPIValidate):
    id: int
    organ_id: int
    organ_name: str
    event_type: OrganEventType
    occurred_at: datetime
    actor_user_id: int | None
    target_user_id: int | None
    owner_only: bool
    details: dict[str, Any]
    actor: AnswerUserBody | None = None
    target: AnswerUserBody | None = None
    inviter: AnswerUserBody | None = None


class AnswerOrganChronicle(AnswerBaseBody):
    organ_id: int
    events: list[OrganEvent]
    page: Page
    count: int


class OrganChronicleRestoreResult(AnswerBaseBody):
    restored: int


class OrganInvitation(BaseAPIValidate):
    invitation_id: UUID
    organ_id: int
    organ_name: str
    inviter_user_id: int
    recipient_user_id: int
    expires_at: datetime


OrganInvitationScope = Literal['incoming', 'outgoing', 'organization']


class AnswerOrganInvitations(AnswerBaseBody):
    invitations: list[OrganInvitation]
    page: Page
    count: int


class OrganApplication(BaseAPIValidate):
    application_id: UUID
    organ_id: int
    organ_name: str
    applicant_user_id: int
    expires_at: datetime


OrganApplicationScope = Literal['outgoing', 'organization']


class AnswerOrganApplications(AnswerBaseBody):
    applications: list[OrganApplication]
    page: Page
    count: int


class AnswerOrganInfoMembers(AnswerOrganInfoBase, AnswerBody):
    members: list[AnswerMemberInfo]
    page: Page | None = None
    count: int = 0

class AnswerOrganInfoDescription(AnswerOrganInfoBase, AnswerBody):
    description: str | None = None

class AnswerAllOrganInfo(AnswerBaseBody):
    search_value: str | None = None
    organs: list[OrganInfo]
    page: Page | None = None
    count: int = 0

class AnswerRedactRank(AnswerBody):
    new_rank: int
    old_rank: int

class AnswerRedactTitul(AnswerBody):
    new_titul: str | None = None
    old_titul: str | None = None

class AnswerOrganSetting(AnswerBody):
    settings: OrganSettingValidate

class AnswerOrganSettingValues(AnswerBody):
    values: dict

class QueryOrganSetting(BaseAPIValidate):
    parametrs: dict

class OrganSettingDefault(BaseAPIValidate):
    parametr: str | None = None
    group: str | None = None
    is_all: bool = False

class QueryOrganSettingDefault(BaseAPIValidate):
    to_default: OrganSettingDefault

class AnswerOrganGive(AnswerBody):
    pass


PositiveId = Annotated[int, Field(gt=0, le=2_147_483_647)]


class WarehouseName(BaseAPIValidate):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]


class WarehouseAccessOverride(BaseAPIValidate):
    """Null для отдельного права означает наследование настройки организации."""
    view: bool | None = None
    deposit: bool | None = None
    withdraw: bool | None = None


class WarehousePermissions(BaseAPIValidate):
    view: bool
    deposit: bool
    withdraw: bool
    manage: bool


class WarehouseInfo(WarehouseName):
    id: int
    permissions: WarehousePermissions
    description: str | None = None


class OrganQuestWeek(BaseAPIValidate):
    week_start: date
    week_end: date
    code: str
    name: str
    kind: Literal['answers', 'team', 'activity']
    target: int
    participants: int
    reward: int


class OrganQuestResult(BaseAPIValidate):
    organ_id: int
    organ_name: str
    points: int
    completions: int
    progress: int


class AnswerOrganQuest(OrganQuestResult):
    quest: OrganQuestWeek
    contributions: dict[int, int]
    warehouse_id: int | None
    reward_item: ItemInfo


class AnswerOrganQuestRanking(BaseAPIValidate):
    quest: OrganQuestWeek
    results: list[OrganQuestResult]
    page: Page
    count: int


class WarehouseSettings(BaseAPIValidate):
    warehouse_id: int
    settings: OrganSettingValidate


class WarehouseSettingsValues(BaseAPIValidate):
    warehouse_id: int
    values: dict


class WarehouseSettingDefault(BaseAPIValidate):
    parametr: Literal['description', 'view', 'deposit', 'withdraw'] | None = None
    group: Literal['appearance', 'permission'] | None = None
    is_all: bool = False

    @model_validator(mode='after')
    def check_target(self):
        if sum((self.parametr is not None, self.group is not None, self.is_all)) != 1:
            raise ValueError('Укажите один параметр, одну группу или сброс всех настроек')
        return self


class QueryWarehouseSettingDefault(BaseAPIValidate):
    to_default: WarehouseSettingDefault


class WarehouseContents(BaseAPIValidate):
    warehouse: WarehouseInfo
    items: list[ItemInfo]
    page: Page
    count: int


class WarehouseTransfer(BaseAPIValidate):
    item_id: PositiveId
    quantity: int = Field(default=1, gt=0, le=MAX_STACK_QUANTITY)
    source_warehouse_id: PositiveId | None = Field(
        default=None, description='Без ID предметы берутся из личного инвентаря участника',
    )
    target_warehouse_id: PositiveId | None = Field(
        default=None, description='Без ID предметы поступают в личный инвентарь участника',
    )

    @model_validator(mode='after')
    def check_endpoints(self):
        if self.source_warehouse_id == self.target_warehouse_id:
            raise ValueError('Укажите разные места отправления и назначения')
        return self


class WarehouseTransferResult(WarehouseTransfer):
    target_quantity: int
