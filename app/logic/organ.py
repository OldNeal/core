from datetime import UTC, datetime, timedelta
from functools import partial
from uuid import UUID, uuid4

from starlette.concurrency import run_in_threadpool

from app.db.models.item import InventoryDB
from app.db.models.main import UserDB
from app.db.models.organ import DEFAULT_WAREHOUSE_NAME, MemberDB, OrganDB, OrganEventDB, WarehouseAccessDB, WarehouseDB
from app.exception.base import PageDontFindError, ParametrValidationException, UserDontFind
from app.exception.item import ItemDontFindException, ItemTransferUnavailableException
from app.exception.organ import (
    OrganWarehousesNotEmptyError,
    WarehouseNotEmptyError,
    WarehouseNotFoundError,
    ALreadyMemberError,
    ALreadyOwnerError,
    ClosenOrganError,
    DontEnterPurposeError,
    DontMemberError,
    ExistOrganError,
    ExistRankError,
    HiddenOrganError,
    InOneOrganError,
    OrganApplicationAlreadyExistsError,
    OrganApplicationNotFoundError,
    OrganApplicationsDisabledError,
    OrganOpenForEntryError,
    OrganChronicleAlreadyRestoredError,
    OrganEventNotFoundError,
    OrganException,
    OrganHasOtherMembersError,
    OrganInvitationAlreadyExistsError,
    OrganInvitationNotFoundError,
    OrganInvitationsDisabledError,
    OrganPermissionNewRankError,
    OrganPermissionPurposeRankError,
    OrganPermissioError,
)
from app.logic.base import BaseLogic, with_user
from app.logging.organ import read_organ_logs
from app.logic.item import ItemLogic
from app.logic.setting import OrganSetting
from app.logic.setting.organ import OWNER_MANAGED_PERMISSION_TAGS, WarehouseSetting
from app.redis.organ import OrganAdmissionStore
from app.validate.api.organ import (
    WarehouseAccessOverride,
    WarehouseContents,
    WarehouseInfo,
    WarehousePermissions,
    WarehouseSettingDefault,
    WarehouseSettings,
    WarehouseSettingsValues,
    WarehouseTransfer,
    WarehouseTransferResult,
    AnswerAllOrganInfo,
    AnswerMemberInfo,
    AnswerOrganAnnouncement,
    AnswerOrganAnnouncementAccess,
    AnswerOrganApplications,
    AnswerOrganChronicle,
    OrganChronicleRestoreResult,
    AnswerOrganGive,
    AnswerOrganInfo,
    AnswerOrganInfoDescription,
    AnswerOrganInfoMembers,
    AnswerOrganInvitations,
    AnswerOrganSetting,
    AnswerOrganSettingValues,
    AnswerRedactRank,
    AnswerRedactTitul,
    ForButtons,
    MemberInfo,
    OrganApplication,
    OrganApplicationScope,
    OrganEvent,
    OrganEventType,
    OrganInfo,
    OrganInvitation,
    OrganInvitationScope,
    OrganSettingDefault,
)

@with_user('member')
class OrganLogic(BaseLogic):
    async def _notify_member(self, action, user, purpose, old_value=None, new_value=None):
        if user.id == purpose.id:
            return
        organ = user.member.organ
        await self.store.message.save_organ_notification(
            action=action, tg_id=purpose.tg_id, ds_id=purpose.ds_id, user_id=purpose.id,
            actor_id=user.id, actor_name=user.name,
            organ_id=organ.id, organ_name=organ.name,
            settings=purpose.setting, old_value=old_value, new_value=new_value,
        )

    def __init__(self, session, user_id: int | None = None, purpose_user_id: int | None = None, organ_id: int | None = None, is_admin: bool = False):
        super().__init__(session, user_id, purpose_user_id, is_admin)
        self.organ_id = organ_id

    def boolean(self, *args, func, **kwargs):
        try:
            return bool(func(*args, **kwargs | {'to_print':False}))
        except:
            return False

    def is_member(self, user: UserDB, to_print: bool = True):
        if user.member is None:
            raise DontMemberError(user_id=user.id, to_print=to_print)
        return user

    def is_not_member(self, user: UserDB, to_print: bool = True):
        if user.member:
            raise ALreadyMemberError(user_id=user.id, to_print=to_print)
        return user

    def is_enter_purpose(self, user: UserDB, purpose: UserDB | None = None, to_print: bool = True):
        if purpose is None or user.id == purpose.id:
            raise DontEnterPurposeError(to_print=to_print)
        return user, purpose
    
    def is_permission(self, user: UserDB, tag: str, to_print: bool = True):
        setting = OrganSetting(user.member.organ.setting)
        if user.member.rank > getattr(setting, tag, 0):
            raise OrganPermissioError(rank=user.member.rank, to_print=to_print)
        return user, setting

    def is_hidden(self, user: UserDB, organ: OrganDB, to_print: bool = True):
        setting = OrganSetting(organ.setting)
        if setting.hidden and not (user.member and user.member.organ_id == organ.id):
            raise HiddenOrganError(to_print=to_print)
        return setting
    
    def is_closen(self, organ: OrganDB, to_print: bool = True):
        setting = OrganSetting(organ.setting)
        if setting.closen:
            raise ClosenOrganError(to_print=to_print)
        return setting

    def is_exist_rank(self, rank: int | None, organ: OrganDB, to_print: bool = True):
        setting = OrganSetting(organ.setting)
        if rank and not(setting.MAX_RANK >= rank >= setting.MIN_RANK):
            raise ExistRankError(rank=rank, to_print=to_print)
        return setting
        
    def is_rank(self, user: UserDB, purpose: UserDB, new_purpose_rank: int | None = None, to_print: bool = True):
        self.in_one_organ(user, purpose)
        if user.member.rank >= purpose.member.rank and user.member.rank != 0:
            raise OrganPermissionPurposeRankError(to_print=to_print)
        if new_purpose_rank and (user.member.rank >= new_purpose_rank or user.member.rank >= purpose.member.rank - 1):
            raise OrganPermissionNewRankError(to_print=to_print)
        return user, purpose

    def in_one_organ(self, user: UserDB, purpose: UserDB, to_print: bool = True):
        if user.member.organ_id != purpose.member.organ_id:
            raise InOneOrganError(to_print=to_print)
        return user, purpose

    def is_owner(self, user: UserDB, to_print: bool = True):
        if user.member.rank != 0:
            raise OrganPermissioError(to_print=to_print)
        return user

    def is_capture(self, owner: AnswerMemberInfo | None, to_print: bool = True):
        if owner:
            raise OrganPermissioError(owner_id=owner.telegram.user, to_print=to_print)
        return True

    async def check_is_member(self, user_id: int | None = None):
        user = await self.get_user(user_id)
        return self.is_member(user)

    async def check_is_not_member(self, user_id: int | None = None):
        user = await self.get_user(user_id)
        return self.is_not_member(user)

    async def check_permission(self, tag: str):
        user = await self.check_is_member(self.user_id)
        return self.is_permission(user, tag)

    async def check_rank(self, user: UserDB, new_purpose_rank: int):
        purpose = await self.get_user()
        return self.is_rank(user, purpose, new_purpose_rank)

    async def check_exist_organ(self, organ_id: int):
        organ = await self.get_organ(organ_id)
        if organ is None:
            raise ExistOrganError()
        return organ

    async def check_organ_admin_permission(self, tag: str, new_rank: int | None = None):
        await self._lock_own_organ()
        user, setting = await self.check_permission(tag)
        purpose = await self.check_is_member(self.purpose_user_id)
        self.is_rank(user, purpose, new_rank)
        return user, purpose

    async def check_capture(self):
        organ_id = await self._lock_own_organ()
        user = await self.check_is_member(self.user_id)
        if user.member.rank == 0:
            raise ALreadyOwnerError()
        if await self.dao.member.get_owner(organ_id) is not None:
            raise OrganPermissioError()
        return user

    async def check_give(self):
        await self._lock_own_organ()
        user = await self.check_is_member(self.user_id)
        purpose = await self.check_is_member()
        self.is_owner(user)
        self.is_enter_purpose(user, purpose)
        return self.in_one_organ(user, purpose)




    async def get_organ(self, id: int | None = None):
        return await self.dao.organ.query_by_id(id or self.organ_id)

    async def get_owner(self, organ_id: int | None = None):
        owner = await self.dao.user.get_organ_owner_by_organ_id(organ_id or self.organ_id)
        return await self.return_owner_info(owner)

    async def return_owner_info(self, owner: UserDB):
        return await self.return_member_info(owner, add_for_buttons=False) if owner else None

    async def return_member_info(self, user: UserDB, purpose: UserDB | None = None, add_for_buttons: bool = True):
        purpose = purpose or user
        return AnswerMemberInfo(
            user=self.return_query_body(user),
            purpose=self.return_query_body(purpose),
            member=(MemberInfo(
                    titul=purpose.member.titul,
                    organ_name=purpose.member.organ.name,
                    organ_id=purpose.member.organ.id,
                    rank=purpose.member.rank,
                    rank_name=purpose.member.rank_name,
                    login_at=purpose.member.created_at.isoformat()
                ) if purpose.member else None),
            for_buttons=(await self.return_for_buttons(user) if add_for_buttons else None)
            )

    async def return_organ_info(self, user: UserDB, purpose: UserDB, organ: OrganDB):
        if organ.is_load_members:
            await organ.awaitable_attrs.members
        return AnswerOrganInfo(
            user=self.return_query_body(user),
            purpose=self.return_query_body(purpose),
            organ=OrganInfo(
                id=organ.id,
                name=organ.name,
                owner=await self.get_owner(organ.id),
                emodzi=organ.emodzi,
                custom_emodzi_id=organ.custom_emodzi_id,
                member_counts=len(organ.members),
                created_at=organ.created_at.isoformat()
                ),
            for_buttons=await self.return_for_buttons(user, organ.id, organ=organ)
            )

    async def return_for_buttons(
        self, user: UserDB, organ_id: int | None = None, *, organ: OrganDB | None = None,
    ) -> ForButtons:
        organ_id = organ_id or self.organ_id
        owner = await self.get_owner(organ_id)
        member = user.member
        is_owner = member is not None and member.rank == 0
        setting = OrganSetting(member.organ.setting) if member is not None else None
        target_setting = OrganSetting(organ.setting) if member is None and organ is not None else None
        return ForButtons(
            is_member=member is not None,
            organ_id=member.organ_id if member is not None else organ_id,
            is_redact_setting=self.boolean(user, 'redact_setting', func=self.is_permission),
            is_redact_rank=self.boolean(user, 'redact_rank', func=self.is_permission),
            is_redact_titul=self.boolean(user, 'redact_titul', func=self.is_permission),
            is_kick=self.boolean(user, 'kick', func=self.is_permission),
            is_capture=self.boolean(owner, func=self.is_capture),
            is_give=is_owner,
            is_delete=is_owner,
            is_invite=setting is not None and setting.invitations_enabled and member.rank <= setting.invite,
            is_organ_invitation_list=is_owner,
            is_join_organ=not target_setting.closen if target_setting is not None else None,
            is_apply=target_setting is not None and target_setting.closen and target_setting.applications_enabled,
            is_review_application=is_owner,
            is_send_announcement=setting is not None and member.rank <= setting.send_announcement,
            is_manage_warehouse=setting is not None and (is_owner or member.rank <= setting.warehouse_manage),
            is_manage_warehouse_access=is_owner,
        )

    async def return_organs_info(self, organs: list[OrganDB]):
        return [OrganInfo(
            id=organ.id,
            name=organ.name,
            owner=await self.get_owner(organ.id),
            emodzi=organ.emodzi,
            custom_emodzi_id=organ.custom_emodzi_id,
            member_counts=len(organ.members),
            created_at=organ.created_at.isoformat()
        ) for organ in organs]


    async def member(self):
        purpose = await self.check_is_member()
        return await self.return_member_info(self.user, purpose)

    async def info(self, id: int | None = None):
        user = await self.get_user()
        organ = await self.check_exist_organ(id or self.organ_id or self.is_member(user).member.organ_id)
        self.is_hidden(user, organ)
        return await self.return_organ_info(user, user, organ)

    async def members(
        self,
        id: int | None = None,
        page: int | None = None,
        per_page: int = 5,
    ):
        user = await self.get_user()
        organ = await self.check_exist_organ(id or self.organ_id or self.is_member(user).member.organ_id)
        self.is_hidden(user, organ)
        members, count = await self.dao.user.get_members_by_organ_id_paginated(
            organ.id,
            page,
            per_page,
        )
        return AnswerOrganInfoMembers(
            user=self.return_query_body(user),
            id=organ.id,
            name=organ.name,
            members=[await self.return_member_info(user, mbr) for mbr in members],
            page=self.pagination(page, per_page, count),
            count=count,
        )
    
    async def description(self, id: int | None = None):
        user = await self.get_user()
        organ = await self.check_exist_organ(id or self.organ_id or self.is_member(user).member.organ_id)
        self.is_hidden(user, organ)
        return AnswerOrganInfoDescription(
            user=self.return_query_body(user),
            id=organ.id,
            name=organ.name,
            description=organ.description
        )

    async def search(self, name: str, page: int | None = None, per_page: int = 5):
        organs, count = await self.dao.organ.search_by_name_paginated(name, page, per_page)
        return AnswerAllOrganInfo(
            search_value=name,
            organs=await self.return_organs_info(organs),
            page=self.pagination(page, per_page, count),
            count=count,
        )

    async def list(self, page: int | None = None, per_page: int = 5):
        organs, count = await self.dao.organ.find_all_paginated(page=page, per_page=per_page)
        return AnswerAllOrganInfo(
            organs=await self.return_organs_info(organs),
            page=self.pagination(page, per_page, count),
            count=count,
        )

    async def organ_top_members(self, page: int | None = None, per_page: int = 5):
        organs, count = await self.dao.organ.top_by_members_paginated(page, per_page)
        return AnswerAllOrganInfo(
            organs=await self.return_organs_info(organs),
            page=self.pagination(page, per_page, count),
            count=count,
        )

    async def organ_top_days(self, page: int | None = None, per_page: int = 5):
        organs, count = await self.dao.organ.top_by_created_at_paginated(page, per_page)
        return AnswerAllOrganInfo(
            organs=await self.return_organs_info(organs),
            page=self.pagination(page, per_page, count),
            count=count,
        )


        
    async def _chronicle_access(self) -> tuple[int, bool]:
        user = await self.get_user(self.user_id)
        if self.organ_id is None:
            member = self.is_member(user).member
            setting = OrganSetting(member.organ.setting)
            return member.organ_id, member.rank <= setting.view_full_chronicle
        if user.member and user.member.organ_id == self.organ_id:
            setting = OrganSetting(user.member.organ.setting)
            return self.organ_id, user.member.rank <= setting.view_full_chronicle
        deleted = await self.dao.organ_event.find_one_or_none({
            'organ_id': self.organ_id,
            'event_type': 'organ_deleted',
            'actor_user_id': user.id,
        })
        if deleted is None:
            raise ExistOrganError()
        return deleted.organ_id, True

    async def chronicle(
        self, page: int, per_page: int, event_type: OrganEventType | None,
        *, participant_id: int | None = None,
        occurred_from: datetime | None = None, occurred_before: datetime | None = None,
    ) -> AnswerOrganChronicle:
        if occurred_from is not None and occurred_before is not None and occurred_from >= occurred_before:
            raise ParametrValidationException('Начало периода должно быть раньше конца')
        organ_id, owner = await self._chronicle_access()
        events, count = await self.dao.organ_event.list_events(
            organ_id, owner, page, per_page, event_type,
            participant_id=participant_id, occurred_from=occurred_from, occurred_before=occurred_before,
        )
        pagination = self._checked_page(page, per_page, count)
        return AnswerOrganChronicle(
            organ_id=organ_id,
            events=await self._chronicle_entries(events),
            page=pagination,
            count=count,
        )

    async def chronicle_event(self, event_id: int) -> OrganEvent:
        organ_id, owner = await self._chronicle_access()
        event = await self.dao.organ_event.get_event(organ_id, owner, event_id)
        if event is None:
            raise OrganEventNotFoundError()
        entry, = await self._chronicle_entries([event])
        return entry

    async def _chronicle_entries(self, events: 'list[OrganEventDB]') -> 'list[OrganEvent]':
        entries = [OrganEvent.model_validate(event) for event in events]
        participants = []
        for entry in entries:
            inviter_id = entry.details.get('inviter_user_id')
            if type(inviter_id) is not int or not 0 < inviter_id <= 2_147_483_647:
                inviter_id = None
            participants.append((entry.actor_user_id, entry.target_user_id, inviter_id))

        user_ids = {user_id for ids in participants for user_id in ids if user_id is not None}
        users = await self.dao.user.select_for_ids(sorted(user_ids)) if user_ids else []
        profiles = {user.id: self.return_query_body(user) for user in users}
        for entry, (actor_id, target_id, inviter_id) in zip(entries, participants, strict=True):
            entry.actor = profiles.get(actor_id)
            entry.target = profiles.get(target_id)
            entry.inviter = profiles.get(inviter_id)
        return entries

    async def restore_chronicle(self) -> OrganChronicleRestoreResult:
        organ_id = await self._lock_own_organ()
        self.is_owner(await self.check_is_member(self.user_id))
        if not await self.dao.organ.claim_chronicle_restore(organ_id):
            raise OrganChronicleAlreadyRestoredError()

        before = await self.dao.organ_event.first_live_event_at(organ_id)
        events = await run_in_threadpool(read_organ_logs, organ_id, before)
        restored = 0
        for offset in range(0, len(events), 500):
            restored += await self.dao.organ_event.import_log_events(events[offset:offset + 500])
        return OrganChronicleRestoreResult(restored=restored)

    def _record_event(
        self, organ: OrganDB, event_type: OrganEventType, *, target_user_id: int | None = None,
        details: dict | None = None,
    ) -> None:
        self.dao.organ_event.record(
            organ.id, organ.name, event_type,
            actor_user_id=self.user_id, target_user_id=target_user_id, details=details,
        )

    async def _lock_own_organ(self) -> int:
        organ_id = await self.dao.member.get_organ_id(self.user_id)
        if organ_id is None or not await self.dao.organ.lock_by_id(organ_id):
            raise DontMemberError(user_id=self.user_id)
        if await self.dao.member.get_organ_id(self.user_id) != organ_id:
            raise DontMemberError(user_id=self.user_id)
        return organ_id

    async def _lock_membership(self, user_id: int) -> None:
        if not await self.dao.user.lock_organ_membership(user_id):
            raise UserDontFind()

    async def _join_organ(
        self, user: UserDB, organ: OrganDB, rank: int, *, reviewer: UserDB | None = None,
        event_type: OrganEventType = 'member_joined', details: dict | None = None,
    ) -> AnswerOrganInfo:
        organ.members.append(MemberDB(user=user, rank=rank))
        self._record_event(organ, event_type, target_user_id=user.id, details={'rank': rank, **(details or {})})
        await self.dao.flush()
        self.log_kwargs = {'organ_name':organ.name, 'organ_id':organ.id}
        self.botlog.organ_login(**self.log_kwargs)
        return await self.return_organ_info(reviewer or user, user, organ)

    async def login(self):
        await self._lock_membership(self.purpose_user_id)
        user = await self.check_is_not_member()
        if not await self.dao.organ.lock_by_id(self.organ_id):
            raise ExistOrganError()
        organ = await self.check_exist_organ(self.organ_id)
        setting = self.is_closen(organ)
        return await self._join_organ(user, organ, setting.start_rank)

    async def announcement_access(self) -> AnswerOrganAnnouncementAccess:
        user = await self.get_user(self.user_id)
        can_send = user.member is not None and self.boolean(
            user, 'send_announcement', func=self.is_permission,
        )
        return AnswerOrganAnnouncementAccess(can_send=can_send)

    async def send_announcement(self, text: str) -> AnswerOrganAnnouncement:
        organ_id = await self._lock_own_organ()
        actor, _ = await self.check_permission('send_announcement')
        members = await self.dao.user.get_members_by_organ_id(organ_id)
        queued_recipients = await self.store.message.save_organ_announcement(
            actor_id=actor.id, actor_name=actor.name,
            organ_id=organ_id, organ_name=actor.member.organ.name,
            text=text, recipients=(member for member in members if member.id != actor.id),
        )
        return AnswerOrganAnnouncement(queued_recipients=queued_recipients)

    async def create_invitation(self) -> OrganInvitation:
        recipient_exists = await self.dao.user.lock_organ_membership(self.purpose_user_id)
        await self._lock_own_organ()
        inviter, setting = await self.check_permission('invite')
        if not setting.invitations_enabled:
            raise OrganInvitationsDisabledError()
        if inviter.id == self.purpose_user_id:
            raise DontEnterPurposeError()
        if not recipient_exists:
            raise UserDontFind()
        recipient = await self.check_is_not_member()
        organ = inviter.member.organ
        invitation = OrganInvitation(
            invitation_id=uuid4(),
            organ_id=organ.id,
            organ_name=organ.name,
            inviter_user_id=inviter.id,
            recipient_user_id=recipient.id,
            expires_at=datetime.now(UTC) + timedelta(minutes=setting.invitation_ttl_minutes),
        )
        notifications = self.store.message.organ_invitation_deliveries(
            invitation, tg_id=recipient.tg_id, ds_id=recipient.ds_id,
            inviter_name=inviter.name, settings=recipient.setting,
        )
        await self._create_admission(
            self.store.organ_invitation, invitation, OrganInvitationAlreadyExistsError, notifications=notifications,
        )
        self._record_admission_event(invitation, 'invitation_created')
        return invitation

    async def get_invitation(self, invitation_id: UUID) -> OrganInvitation:
        invitation = await self.store.organ_invitation.get(invitation_id)
        if invitation is None or self.user_id not in (invitation.inviter_user_id, invitation.recipient_user_id):
            raise OrganInvitationNotFoundError()
        return invitation

    async def list_invitations(
        self, scope: OrganInvitationScope, page: int, per_page: int,
    ) -> AnswerOrganInvitations:
        subject_id = self.user_id
        if scope == 'organization':
            owner = self.is_owner(await self.check_is_member(self.user_id))
            subject_id = owner.member.organ_id

        invitations = await self.store.organ_invitation.list_pending(scope, subject_id)
        start = page * per_page
        return AnswerOrganInvitations(
            invitations=invitations[start:start + per_page],
            page=self._checked_page(page, per_page, len(invitations)),
            count=len(invitations),
        )

    def _checked_page(self, page: int, per_page: int, count: int):
        pagination = self.pagination(page, per_page, count)
        if page > 0 and page >= pagination.max:
            raise PageDontFindError(page=page)
        return pagination

    async def accept_invitation(self, invitation_id: UUID) -> AnswerOrganInfo:
        await self._lock_membership(self.user_id)
        invitation = await self.get_invitation(invitation_id)
        if invitation.recipient_user_id != self.user_id:
            raise OrganInvitationNotFoundError()
        user = await self.check_is_not_member()
        if not await self.dao.organ.lock_by_id(invitation.organ_id):
            raise ExistOrganError()
        organ = await self.check_exist_organ(invitation.organ_id)
        setting = OrganSetting(organ.setting)
        if not setting.invitations_enabled:
            raise OrganInvitationsDisabledError()
        inviter = await self.dao.member.query_by_user_id(invitation.inviter_user_id)
        if inviter is None or inviter.organ_id != organ.id or inviter.rank > setting.invite:
            raise OrganInvitationNotFoundError()

        result = await self._join_organ(
            user, organ, setting.start_rank, event_type='invitation_accepted',
            details={'invitation_id': str(invitation_id), 'inviter_user_id': invitation.inviter_user_id},
        )
        await self._consume_admission(self.store.organ_invitation, invitation, OrganInvitationNotFoundError)
        return result

    def _record_admission_event(
        self, record: OrganInvitation | OrganApplication, event_type: OrganEventType,
    ) -> None:
        if isinstance(record, OrganInvitation):
            target_id = record.recipient_user_id
            details = {'invitation_id': str(record.invitation_id), 'inviter_user_id': record.inviter_user_id}
        else:
            target_id = record.applicant_user_id
            details = {'application_id': str(record.application_id)}
        self.dao.organ_event.record(
            record.organ_id, record.organ_name, event_type,
            actor_user_id=self.user_id, target_user_id=target_id, owner_only=True,
            details=details | {'expires_at': record.expires_at.isoformat()},
        )

    async def _create_admission[Record: (OrganInvitation, OrganApplication)](
        self, storage: OrganAdmissionStore[Record], record: Record, duplicate_error: type[OrganException],
        *, notifications: dict[str, dict[str, str | int]] | None = None,
    ) -> None:
        self.dao.session.info.setdefault('after_rollback', []).append(
            partial(storage.delete, record, notification_keys=tuple(notifications or ())),
        )
        if not await storage.create(record, notifications=notifications):
            raise duplicate_error()

    async def _consume_admission[Record: (OrganInvitation, OrganApplication)](
        self, storage: OrganAdmissionStore[Record], record: Record, missing_error: type[OrganException],
    ) -> None:
        # Restore the original deadline before releasing the membership lock on rollback.
        callbacks = self.dao.session.info.setdefault('after_rollback', [])
        restore = partial(storage.create, record)
        callbacks.append(restore)
        if not await storage.delete(record):
            callbacks.remove(restore)
            raise missing_error()

    async def close_invitation(self, invitation_id: UUID, *, revoke: bool) -> None:
        invitation = await self.get_invitation(invitation_id)
        actor_id = invitation.inviter_user_id if revoke else invitation.recipient_user_id
        if self.user_id != actor_id:
            raise OrganInvitationNotFoundError()
        await self._lock_membership(invitation.recipient_user_id)
        await self.dao.organ.lock_by_id(invitation.organ_id)
        invitation = await self.get_invitation(invitation_id)
        await self._consume_admission(self.store.organ_invitation, invitation, OrganInvitationNotFoundError)
        self._record_admission_event(invitation, 'invitation_revoked' if revoke else 'invitation_declined')

    async def create_application(self) -> OrganApplication:
        await self._lock_membership(self.user_id)
        applicant = await self.check_is_not_member(self.user_id)
        if not await self.dao.organ.lock_by_id(self.organ_id):
            raise ExistOrganError()
        organ = await self.check_exist_organ(self.organ_id)
        setting = self.is_hidden(applicant, organ)
        if not setting.closen:
            raise OrganOpenForEntryError()
        if not setting.applications_enabled:
            raise OrganApplicationsDisabledError()
        application = OrganApplication(
            application_id=uuid4(),
            organ_id=organ.id,
            organ_name=organ.name,
            applicant_user_id=applicant.id,
            expires_at=datetime.now(UTC) + timedelta(minutes=setting.application_ttl_minutes),
        )
        reviewer = await self.dao.user.get_organ_owner_by_organ_id(organ.id)
        notifications = (
            self.store.message.organ_application_deliveries(application, applicant, reviewer)
            if reviewer is not None else {}
        )
        await self._create_admission(
            self.store.organ_application, application, OrganApplicationAlreadyExistsError,
            notifications=notifications,
        )
        self._record_admission_event(application, 'application_created')
        return application

    async def _find_application(self, application_id: UUID) -> OrganApplication:
        application = await self.store.organ_application.get(application_id)
        if application is None:
            raise OrganApplicationNotFoundError()
        return application

    async def _application_reviewer(self, application: OrganApplication) -> UserDB:
        reviewer = await self.dao.user.query_by_user_id(self.user_id)
        member = reviewer.member if reviewer is not None else None
        if member is None or member.organ_id != application.organ_id or member.rank != 0:
            raise OrganApplicationNotFoundError()
        return reviewer

    async def get_application(self, application_id: UUID) -> OrganApplication:
        application = await self._find_application(application_id)
        if application.applicant_user_id != self.user_id:
            await self._application_reviewer(application)
        return application

    async def list_applications(
        self, scope: OrganApplicationScope, page: int, per_page: int,
    ) -> AnswerOrganApplications:
        subject_id = self.user_id
        if scope == 'organization':
            owner = self.is_owner(await self.check_is_member(self.user_id))
            subject_id = owner.member.organ_id

        applications = await self.store.organ_application.list_pending(scope, subject_id)
        start = page * per_page
        return AnswerOrganApplications(
            applications=applications[start:start + per_page],
            page=self._checked_page(page, per_page, len(applications)),
            count=len(applications),
        )

    async def accept_application(self, application_id: UUID) -> AnswerOrganInfo:
        application = await self._find_application(application_id)
        await self._lock_membership(application.applicant_user_id)
        application = await self._find_application(application_id)
        if not await self.dao.organ.lock_by_id(application.organ_id):
            raise ExistOrganError()
        reviewer = await self._application_reviewer(application)
        applicant = await self.check_is_not_member(application.applicant_user_id)
        organ = await self.check_exist_organ(application.organ_id)
        setting = OrganSetting(organ.setting)
        if not setting.applications_enabled:
            raise OrganApplicationsDisabledError()

        result = await self._join_organ(
            applicant, organ, setting.start_rank, reviewer=reviewer, event_type='application_accepted',
            details={'application_id': str(application_id)},
        )
        await self._consume_admission(self.store.organ_application, application, OrganApplicationNotFoundError)
        self._notify_application_decision('application_accepted', application, reviewer, applicant)
        return result

    def _notify_application_decision(
        self, action: str, application: OrganApplication, reviewer: UserDB, applicant: UserDB,
    ) -> None:
        self.dao.session.info.setdefault('after_commit', []).append(partial(
            self.store.message.save_organ_notification,
            action=action, tg_id=applicant.tg_id, ds_id=applicant.ds_id, user_id=applicant.id,
            actor_id=reviewer.id, actor_name=reviewer.name,
            organ_id=application.organ_id, organ_name=application.organ_name, settings=applicant.setting,
        ))

    async def close_application(self, application_id: UUID, *, revoke: bool) -> None:
        application = await self._find_application(application_id)
        await self._lock_membership(application.applicant_user_id)
        await self.dao.organ.lock_by_id(application.organ_id)
        application = await self._find_application(application_id)
        if revoke:
            if application.applicant_user_id != self.user_id:
                raise OrganApplicationNotFoundError()
        else:
            reviewer = await self._application_reviewer(application)
            applicant = await self.dao.user.query_by_user_id(application.applicant_user_id)
            if applicant is not None:
                self._notify_application_decision('application_declined', application, reviewer, applicant)
        await self._consume_admission(self.store.organ_application, application, OrganApplicationNotFoundError)
        self._record_admission_event(application, 'application_withdrawn' if revoke else 'application_declined')
    
    async def exit(self):
        await self._lock_own_organ()
        user = await self.check_is_member(self.user_id)
        organ = user.member.organ
        old_rank = user.member.rank
        self._record_event(
            organ, 'member_left', target_user_id=user.id, details={'old_rank': old_rank, 'old_title': user.member.titul},
        )
        user.member = None
        await self.dao.flush()
        self.log_kwargs = {'organ_name':organ.name, 'organ_id':organ.id}
        self.botlog.organ_exit(old_rank=old_rank, **self.log_kwargs)
        return await self.return_organ_info(user, user, organ)
    
    async def create(self, name: str):
        await self._lock_membership(self.purpose_user_id)
        user = await self.check_is_not_member()
        organ = await self.dao.organ.add({'name':name})
        user.member = MemberDB(user_id=user.id, organ_id=organ.id, rank=0)
        self.dao.session.add(WarehouseDB(organ_id=organ.id, name=DEFAULT_WAREHOUSE_NAME))
        self._record_event(organ, 'organ_created', target_user_id=user.id, details={'rank': 0})
        await self.dao.flush()
        self.log_kwargs = {'organ_name':organ.name, 'organ_id':organ.id}
        self.botlog.organ_create(**self.log_kwargs)
        return await self.return_organ_info(user, user, organ)

    async def delete(self):
        await self._lock_own_organ()
        user = await self.check_is_member(self.user_id)
        if user.member.organ_id != self.organ_id or user.member.rank != 0:
            raise OrganPermissioError()
        organ = await self.check_exist_organ(self.organ_id)
        members = await organ.awaitable_attrs.members
        if len(members) != 1:
            raise OrganHasOtherMembersError()
        if members[0].user_id != user.id:
            raise OrganPermissioError()
        if await self.dao.warehouse.has_items(organ_id=organ.id):
            raise OrganWarehousesNotEmptyError()
        self._record_event(organ, 'organ_deleted')
        await self.dao.organ.delete_one_by_id(organ.id)
        return {"deleted": True}
 
    async def settings(self):
        user, setting = await self.check_permission('redact_setting')
        return AnswerOrganSetting(user=self.return_query_body(user), settings=setting.validate)
    
    async def settings_values(self):
        user, setting = await self.check_permission('redact_setting')
        return AnswerOrganSettingValues(user=self.return_query_body(user), values=setting.public_values)

    def _record_settings_event(
        self, organ: OrganDB, event_type: OrganEventType, old_setting: dict, new_setting: dict,
    ) -> None:
        changes = {
            tag: {'old': old_setting[tag], 'new': value}
            for tag, value in new_setting.items()
            if old_setting[tag] != value
        }
        if changes:
            self._record_event(organ, event_type, details={'changes': changes})

    async def settings_redact(self, parametrs: dict):
        await self._lock_own_organ()
        user, setting = await self.check_permission('redact_setting')
        setting.check_tag(parametrs)
        if any(not setting.is_editable(tag) for tag in parametrs):
            raise OrganPermissioError()
        if user.member.rank != 0 and OWNER_MANAGED_PERMISSION_TAGS.intersection(parametrs):
            raise OrganPermissioError()
        organ = user.member.organ
        old_setting = setting.values
        old_public_values = setting.public_values
        setting.update(parametrs)
        if setting.quest_warehouse_id is not None and 'quest_warehouse_id' in parametrs:
            warehouse = await self.dao.warehouse.find_one_or_none({
                'id': setting.quest_warehouse_id, 'organ_id': organ.id,
            })
            if warehouse is None:
                raise WarehouseNotFoundError()
        organ.setting = setting.model_dump_db()
        self.dao.organ.update_obj(organ, organ.setting)
        setting = OrganSetting(organ.setting)
        self._record_settings_event(organ, 'settings_changed', old_public_values, setting.public_values)
        await self.dao.flush()
        self.log_kwargs = {'organ_name':user.member.organ.name, 'organ_id':user.member.organ.id}
        self.botlog.organ_setting(old_setting=old_setting, new_setting=setting.values, **self.log_kwargs)
        return AnswerOrganSetting(user=self.return_query_body(user), settings=setting.validate)
    
    async def settings_default(self, default: OrganSettingDefault):
        await self._lock_own_organ()
        user, setting = await self.check_permission('redact_setting')
        organ = user.member.organ
        old_setting = setting.values
        old_public_values = setting.public_values
        if default.parametr is not None:
            setting.check_tag({default.parametr: None})
            if not setting.is_editable(default.parametr):
                raise OrganPermissioError()
        if user.member.rank != 0:
            if default.parametr in OWNER_MANAGED_PERMISSION_TAGS:
                raise OrganPermissioError()
            owner_settings = {
                tag: value for tag, value in setting.model_dump_db().items() if tag in OWNER_MANAGED_PERMISSION_TAGS
            }
        else:
            owner_settings = {}
        if default.is_all:
            protected_settings = {
                tag: value for tag, value in setting.model_dump_db().items() if not setting.is_editable(tag)
            }
            setting.to_default()
            organ.setting = protected_settings | owner_settings
            user.member.organ.description = None
            user.member.organ.emodzi = None
            user.member.organ.custom_emodzi_id = None
        elif default.group == 'appearance':
            user.member.organ.setting = setting.to_default(default.group)
            default_setting = setting.model_dump_db(True)
            default_setting.pop('name')
            self.dao.organ.update_obj(user.member.organ, default_setting)
        elif default.group:
            user.member.organ.setting = setting.to_default(default.group)
        elif default.parametr:
            values = setting.model_dump_db()
            values.pop(default.parametr, None)
            organ.setting = values
            if default.parametr in ('description', 'emodzi', 'custom_emodzi_id'):
                setattr(organ, default.parametr, None)
        else:
            raise
        if owner_settings and default.group and not default.is_all:
            organ.setting = setting.model_dump_db() | owner_settings
        setting = OrganSetting(organ.setting)
        self._record_settings_event(organ, 'settings_reset', old_public_values, setting.public_values)
        await self.dao.flush()
        self.log_kwargs = {'organ_name':user.member.organ.name, 'organ_id':user.member.organ.id}
        self.botlog.organ_setting_default(old_setting=old_setting, **self.log_kwargs)
        return AnswerOrganSetting(user=self.return_query_body(user), settings=setting.validate)



    
    async def rank_redact(self, operation: str, rank: int | None = None):
        user, purpose = await self.check_organ_admin_permission('redact_rank', rank)
        self.is_enter_purpose(user, purpose)
        self.is_exist_rank(rank, user.member.organ)
        old_rank = purpose.member.rank
        if rank:
            purpose.member.rank = rank
        elif operation == 'up':
            purpose.member.rank -= 1
        elif operation == 'down':
            purpose.member.rank += 1
        new_rank = purpose.member.rank
        self.is_exist_rank(new_rank, user.member.organ)
        if old_rank != new_rank:
            self._record_event(
                user.member.organ, 'rank_changed', target_user_id=purpose.id,
                details={'old_rank': old_rank, 'new_rank': new_rank},
            )
        await self.dao.flush()
        self.log_kwargs = self.log_kwargs | {'organ_name':user.member.organ.name, 'organ_id':user.member.organ.id}
        self.botlog.organ_rank(old_rank=old_rank, new_rank=new_rank, **self.log_kwargs)
        if old_rank != new_rank:
            await self._notify_member('rank', user, purpose, old_rank, new_rank)
        return AnswerRedactRank(
            user=self.return_query_body(user),
            purpose=self.return_query_body(purpose),
            new_rank=new_rank,
            old_rank=old_rank,
        )
    
    async def kick(self):
        user, purpose = await self.check_organ_admin_permission('kick')
        self.is_enter_purpose(user, purpose)
        old_rank = purpose.member.rank
        self._record_event(
            user.member.organ, 'member_kicked', target_user_id=purpose.id,
            details={'old_rank': old_rank, 'old_title': purpose.member.titul},
        )
        purpose.member = None
        await self.dao.flush()
        self.log_kwargs = self.log_kwargs | {'organ_name':user.member.organ.name, 'organ_id':user.member.organ.id}
        self.botlog.organ_kick(old_rank=old_rank, **self.log_kwargs)
        await self._notify_member('kick', user, purpose, old_rank)
        return await self.return_organ_info(user, purpose, user.member.organ)
    
    async def titul_redact(self, titul: str | None = None):
        user, purpose = await self.check_organ_admin_permission('redact_titul')
        old_titul = purpose.member.titul
        purpose.member.titul = titul
        if old_titul != titul:
            self._record_event(
                user.member.organ, 'title_changed', target_user_id=purpose.id,
                details={'old_title': old_titul, 'new_title': titul},
            )
        await self.dao.flush()
        self.log_kwargs = self.log_kwargs | {'organ_name':user.member.organ.name, 'organ_id':user.member.organ.id}
        self.botlog.organ_titul(old_titul=old_titul, new_titul=purpose.member.titul, **self.log_kwargs)
        if old_titul != titul:
            await self._notify_member('titul', user, purpose, old_titul, titul)
        return AnswerRedactTitul(
            user=self.return_query_body(user),
            purpose=self.return_query_body(purpose),
            new_titul=titul,
            old_titul=old_titul,
        )

    async def capture(self):
        user = await self.check_capture()
        old_rank = user.member.rank
        user.member.rank = 0
        self._record_event(
            user.member.organ, 'leadership_claimed', target_user_id=user.id, details={'old_rank': old_rank, 'new_rank': 0},
        )
        await self.dao.flush()
        self.log_kwargs = {'organ_name':user.member.organ.name, 'organ_id':user.member.organ.id}
        self.botlog.organ_rank(old_rank=old_rank, new_rank=user.member.rank, **self.log_kwargs)
        return await self.info()
    
    async def give(self):
        user, purpose = await self.check_give()
        old_rank = user.member.rank
        old_rank_purpose = purpose.member.rank
        user.member.rank = 1
        purpose.member.rank = 0
        self._record_event(
            user.member.organ, 'leadership_transferred', target_user_id=purpose.id,
            details={
                'old_leader_rank': old_rank, 'new_rank_of_old_leader': user.member.rank,
                'old_rank_of_new_leader': old_rank_purpose, 'new_leader_rank': purpose.member.rank,
            },
        )
        await self.dao.flush()
        self.log_kwargs = self.log_kwargs | {'organ_name':user.member.organ.name, 'organ_id':user.member.organ.id}
        self.botlog.organ_rank(old_rank=old_rank, new_rank=user.member.rank, **self.log_kwargs)
        self.botlog.organ_rank(old_rank=old_rank_purpose, new_rank=purpose.member.rank, **self.log_kwargs)
        await self._notify_member('give', user, purpose, old_rank_purpose, purpose.member.rank)
        return AnswerOrganGive(
            user=await self.query_body(self.user_id),
            purpose=await self.query_body(purpose.id),
        )


class WarehouseLogic(BaseLogic):
    async def _member(self) -> MemberDB:
        # Serialize warehouse changes with rank, membership and organization changes.
        organ_id = await self.dao.member.get_organ_id(self.user_id)
        if organ_id is None or not await self.dao.organ.lock_by_id(organ_id):
            raise DontMemberError(user_id=self.user_id)
        member = await self.dao.member.find_one_or_none({'user_id': self.user_id, 'organ_id': organ_id})
        if member is None:
            raise DontMemberError(user_id=self.user_id)
        return member

    @staticmethod
    def _permissions(
        member: MemberDB, setting: OrganSetting, warehouse: WarehouseSetting, override: WarehouseAccessDB | None,
    ) -> WarehousePermissions:
        def permits(action: str) -> bool:
            if member.rank == 0:
                return True
            value = getattr(override, action, None)
            if value is not None:
                return value
            rank = getattr(warehouse, action)
            return member.rank <= (getattr(setting, f'warehouse_{action}') if rank is None else rank)

        return WarehousePermissions(
            view=permits('view'),
            deposit=permits('deposit'),
            withdraw=permits('withdraw'),
            manage=member.rank <= setting.warehouse_manage,
        )

    async def _warehouse(self, member: MemberDB, warehouse_id: int) -> WarehouseDB:
        warehouse = await self.dao.warehouse.find_one_or_none({'id': warehouse_id, 'organ_id': member.organ_id})
        if warehouse is None:
            raise WarehouseNotFoundError()
        return warehouse

    async def _access(self, warehouse_id: int, member_id: int) -> WarehouseAccessDB | None:
        return await self.dao.warehouse_access.find_one_or_none({
            'warehouse_id': warehouse_id, 'member_id': member_id,
        })

    @staticmethod
    def _setting(warehouse: WarehouseDB) -> WarehouseSetting:
        return WarehouseSetting((warehouse.setting or {}) | {'name': warehouse.name})

    def _summary(
        self, member: MemberDB, warehouse: WarehouseDB, setting: OrganSetting, override: WarehouseAccessDB | None,
    ) -> WarehouseInfo:
        warehouse_setting = self._setting(warehouse)
        return WarehouseInfo(
            id=warehouse.id,
            name=warehouse.name,
            description=warehouse_setting.description,
            permissions=self._permissions(member, setting, warehouse_setting, override),
        )

    async def _info(self, member: MemberDB, warehouse: WarehouseDB) -> WarehouseInfo:
        override = await self._access(warehouse.id, member.id)
        return self._summary(member, warehouse, OrganSetting(member.organ.setting), override)

    async def list(self) -> list[WarehouseInfo]:
        member = await self._member()
        setting = OrganSetting(member.organ.setting)
        result = []
        for warehouse, override in await self.dao.warehouse.list_for_member(member.organ_id, member.id):
            info = self._summary(member, warehouse, setting, override)
            if any(info.permissions.model_dump().values()):
                result.append(info)
        return result

    async def contents(self, warehouse_id: int, page: int, per_page: int) -> WarehouseContents:
        member = await self._member()
        warehouse = await self._warehouse(member, warehouse_id)
        info = await self._info(member, warehouse)
        if not info.permissions.view:
            raise OrganPermissioError()
        inventory = await self.dao.inventory.query_by_warehouse_id(warehouse.id)
        items, count = [], 0
        if inventory is not None:
            items, count = await self.dao.item.query_inventory_paginated(inventory.id, page, per_page)
        return WarehouseContents(
            warehouse=info,
            items=[ItemLogic.item_info(sketch, quantity) for sketch, quantity in items],
            page=self.pagination(page, per_page, count),
            count=count,
        )

    async def _manager(self) -> MemberDB:
        member = await self._member()
        if member.rank > OrganSetting(member.organ.setting).warehouse_manage:
            raise OrganPermissioError()
        return member

    async def create(self, name: str) -> WarehouseInfo:
        member = await self._manager()
        warehouse = await self.dao.warehouse.add({'organ_id': member.organ_id, 'name': name})
        return await self._info(member, warehouse)

    async def rename(self, warehouse_id: int, name: str) -> WarehouseInfo:
        member = await self._manager()
        warehouse = await self._warehouse(member, warehouse_id)
        warehouse.name = name
        return await self._info(member, warehouse)

    async def delete(self, warehouse_id: int) -> None:
        member = await self._manager()
        warehouse = await self._warehouse(member, warehouse_id)
        if await self.dao.warehouse.has_items(organ_id=member.organ_id, warehouse_id=warehouse.id):
            raise WarehouseNotEmptyError()
        if member.organ.setting.get('quest_warehouse_id') == warehouse.id:
            member.organ.setting = OrganSetting(member.organ.setting).update({'quest_warehouse_id': None}).model_dump_db()
        await self.dao.session.delete(warehouse)

    async def _owner_warehouse(self, warehouse_id: int) -> WarehouseDB:
        member = await self._member()
        if member.rank != 0:
            raise OrganPermissioError()
        return await self._warehouse(member, warehouse_id)

    async def settings(self, warehouse_id: int) -> WarehouseSettings:
        warehouse = await self._owner_warehouse(warehouse_id)
        return WarehouseSettings(warehouse_id=warehouse.id, settings=self._setting(warehouse).validate)

    async def settings_values(self, warehouse_id: int) -> WarehouseSettingsValues:
        warehouse = await self._owner_warehouse(warehouse_id)
        return WarehouseSettingsValues(warehouse_id=warehouse.id, values=self._setting(warehouse).public_values)

    def _save_settings(self, warehouse: WarehouseDB, setting: WarehouseSetting) -> WarehouseSettings:
        values = setting.model_dump_db()
        values.pop('name', None)
        warehouse.name = setting.name
        warehouse.setting = values
        return WarehouseSettings(warehouse_id=warehouse.id, settings=setting.validate)

    async def settings_redact(self, warehouse_id: int, parametrs: dict) -> WarehouseSettings:
        warehouse = await self._owner_warehouse(warehouse_id)
        setting = self._setting(warehouse)
        setting.check_tag(parametrs)
        if any(not setting.is_editable(tag) for tag in parametrs):
            raise OrganPermissioError()
        return self._save_settings(warehouse, setting.update(parametrs))

    async def settings_default(self, warehouse_id: int, default: WarehouseSettingDefault) -> WarehouseSettings:
        warehouse = await self._owner_warehouse(warehouse_id)
        setting = self._setting(warehouse)
        if default.parametr is not None:
            setting.check_tag({default.parametr: None})
            if not setting.is_editable(default.parametr):
                raise OrganPermissioError()
            setting.update({default.parametr: None})
        else:
            setting.to_default(default.group)
        return self._save_settings(warehouse, setting)

    async def access_settings(
        self, warehouse_id: int, user_id: int, update: WarehouseAccessOverride | None = None,
    ) -> WarehouseAccessOverride:
        warehouse = await self._owner_warehouse(warehouse_id)
        target = await self.dao.member.find_one_or_none({'user_id': user_id, 'organ_id': warehouse.organ_id})
        if target is None:
            raise InOneOrganError()
        override = await self._access(warehouse.id, target.id)
        if update is None:
            return WarehouseAccessOverride.model_validate(override) if override else WarehouseAccessOverride()
        if all(value is None for value in update.model_dump().values()):
            if override is not None:
                await self.dao.session.delete(override)
        elif override is None:
            self.dao.session.add(WarehouseAccessDB(
                warehouse_id=warehouse.id, member_id=target.id, **update.model_dump(),
            ))
        else:
            self.dao.update_object(override, update.model_dump())
        return update

    async def transfer(self, request: WarehouseTransfer) -> WarehouseTransferResult:
        source_id = request.source_warehouse_id
        target_id = request.target_warehouse_id
        # Personal inventory and membership paths lock the user before the organization.
        if source_id is None or target_id is None:
            if not await self.dao.user.lock_inventories(self.user_id):
                raise UserDontFind()
        member = await self._member()
        for warehouse_id, action in ((source_id, 'withdraw'), (target_id, 'deposit')):
            if warehouse_id is not None:
                warehouse = await self._warehouse(member, warehouse_id)
                if not getattr((await self._info(member, warehouse)).permissions, action):
                    raise OrganPermissioError()
        sketch = await self.dao.item_sketch.query_by_id(request.item_id)
        if sketch is None:
            raise ItemDontFindException()
        parameters = ItemLogic.parameters(sketch)
        if target_id is not None and not (parameters.transferable and parameters.warehouse_deposit_allowed):
            raise ItemTransferUnavailableException(message='Этот предмет нельзя положить на склад')

        source = await self._inventory(source_id)
        target = await self._inventory(target_id)
        if target is None:
            target = InventoryDB(warehouse_id=target_id, user_id=self.user_id if target_id is None else None)
            self.dao.session.add(target)
            await self.dao.flush()
        items = ItemLogic(self.dao.session, user_id=self.user_id)
        target_quantity = await items.move_stacks(source, target, request.item_id, request.quantity)
        return WarehouseTransferResult(**request.model_dump(), target_quantity=target_quantity)

    async def _inventory(self, warehouse_id: int | None) -> InventoryDB | None:
        if warehouse_id is None:
            return await self.dao.inventory.query_by_user_id(self.user_id)
        return await self.dao.inventory.query_by_warehouse_id(warehouse_id)
