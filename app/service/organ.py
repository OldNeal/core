from datetime import datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.logic.organ import OrganLogic, WarehouseLogic
from app.logic.organ_quest import OrganQuestLogic
from app.service.base import BaseService
from app.validate.api.organ import (
    AnswerOrganAnnouncement,
    AnswerOrganAnnouncementAccess,
    AnswerOrganApplications,
    AnswerOrganChronicle,
    AnswerOrganInfo,
    AnswerOrganQuest,
    AnswerOrganQuestRanking,
    AnswerOrganInvitations,
    OrganApplication,
    OrganApplicationScope,
    OrganEvent,
    OrganEventType,
    OrganChronicleRestoreResult,
    OrganInvitation,
    OrganInvitationScope,
    WarehouseAccessOverride,
    WarehouseContents,
    WarehouseInfo,
    WarehouseSettingDefault,
    WarehouseSettings,
    WarehouseSettingsValues,
    WarehouseTransfer,
    WarehouseTransferResult,
)

class OrganService(BaseService):
    def __init__(self, session, user_id: int | None = None, purpose_user_id: int | None = None, organ_id: int | None = None, is_admin: bool = False):
        super().__init__(session, user_id, purpose_user_id, is_admin)
        self.logic = OrganLogic(session, user_id=user_id, purpose_user_id=purpose_user_id, organ_id=organ_id, is_admin=self.is_admin)

    async def member(self):
        return await self.logic.member()

    async def quest(self) -> AnswerOrganQuest:
        return await OrganQuestLogic(self.session, self.user_id).info()

    async def quest_ranking(self, weeks_ago: int, page: int, per_page: int) -> AnswerOrganQuestRanking | None:
        return await OrganQuestLogic(self.session, self.user_id).ranking(weeks_ago, page, per_page)
    
    async def info(self):
        return await self.logic.info()

    async def members(self, page: int | None = None, per_page: int = 5):
        return await self.logic.members(page=page, per_page=per_page)
    
    async def description(self):
        return await self.logic.description()

    async def chronicle(
        self, page: int, per_page: int, event_type: OrganEventType | None,
        *, participant_id: int | None = None,
        occurred_from: datetime | None = None, occurred_before: datetime | None = None,
    ) -> AnswerOrganChronicle:
        return await self.logic.chronicle(
            page, per_page, event_type,
            participant_id=participant_id, occurred_from=occurred_from, occurred_before=occurred_before,
        )

    async def chronicle_event(self, event_id: int) -> OrganEvent:
        return await self.logic.chronicle_event(event_id)

    async def restore_chronicle(self) -> OrganChronicleRestoreResult:
        return await self.logic.restore_chronicle()
    
    async def search(
        self, name: str, page: int | None = None, per_page: int = 5, *, applications_only: bool = False,
    ):
        return await self.logic.search(name, page, per_page, applications_only=applications_only)

    async def list(self, page: int | None = None, per_page: int = 5, *, applications_only: bool = False):
        return await self.logic.list(page, per_page, applications_only=applications_only)
    
    async def organ_top_members(self, page: int | None = None, per_page: int = 5):
        return await self.logic.organ_top_members(page, per_page)
    
    async def organ_top_days(self, page: int | None = None, per_page: int = 5):
        return await self.logic.organ_top_days(page, per_page)
    
    async def login(self):
        return await self.logic.login()

    async def announcement_access(self) -> AnswerOrganAnnouncementAccess:
        return await self.logic.announcement_access()

    async def send_announcement(self, text: str) -> AnswerOrganAnnouncement:
        return await self.logic.send_announcement(text)

    async def create_invitation(self) -> OrganInvitation:
        return await self.logic.create_invitation()

    async def get_invitation(self, invitation_id: UUID) -> OrganInvitation:
        return await self.logic.get_invitation(invitation_id)

    async def list_invitations(
        self, scope: OrganInvitationScope, page: int, per_page: int,
    ) -> AnswerOrganInvitations:
        return await self.logic.list_invitations(scope, page, per_page)

    async def accept_invitation(self, invitation_id: UUID) -> AnswerOrganInfo:
        return await self.logic.accept_invitation(invitation_id)

    async def decline_invitation(self, invitation_id: UUID) -> None:
        await self.logic.close_invitation(invitation_id, revoke=False)

    async def revoke_invitation(self, invitation_id: UUID) -> None:
        await self.logic.close_invitation(invitation_id, revoke=True)

    async def create_application(self) -> OrganApplication:
        return await self.logic.create_application()

    async def get_application(self, application_id: UUID) -> OrganApplication:
        return await self.logic.get_application(application_id)

    async def list_applications(
        self, scope: OrganApplicationScope, page: int, per_page: int,
    ) -> AnswerOrganApplications:
        return await self.logic.list_applications(scope, page, per_page)

    async def accept_application(self, application_id: UUID) -> AnswerOrganInfo:
        return await self.logic.accept_application(application_id)

    async def decline_application(self, application_id: UUID) -> None:
        await self.logic.close_application(application_id, revoke=False)

    async def revoke_application(self, application_id: UUID) -> None:
        await self.logic.close_application(application_id, revoke=True)
    
    async def exit(self):
        return await self.logic.exit()

    async def create(self, name: str):
        return await self.logic.create(name)

    async def delete(self):
        return await self.logic.delete()
    
    async def settings(self):
        return await self.logic.settings()
    
    async def settings_values(self):
        return await self.logic.settings_values()
    
    async def settings_redact(self, parametrs: dict):
        return await self.logic.settings_redact(parametrs)
    
    async def settings_default(self, default):
        return await self.logic.settings_default(default)
    
    async def uprank(self, rank: int | None = None):
        return await self.logic.rank_redact('up', rank)
    
    async def downrank(self, rank: int | None = None):
        return await self.logic.rank_redact('down', rank)
    
    async def kick(self):
        return await self.logic.kick()
    
    async def titul_redact(self, titul: str):
        return await self.logic.titul_redact(titul)
    
    async def titul_delete(self):
        return await self.logic.titul_redact()
    
    async def capture(self):
        return await self.logic.capture()
    
    async def give(self):
        return await self.logic.give()


class WarehouseService(BaseService):
    def __init__(self, session: AsyncSession, user_id: int):
        super().__init__(session, user_id)
        self.logic = WarehouseLogic(session, user_id)

    async def list(self) -> list[WarehouseInfo]:
        return await self.logic.list()

    async def create(self, name: str) -> WarehouseInfo:
        return await self.logic.create(name)

    async def transfer(self, request: WarehouseTransfer) -> WarehouseTransferResult:
        return await self.logic.transfer(request)

    async def contents(self, warehouse_id: int, page: int, per_page: int) -> WarehouseContents:
        return await self.logic.contents(warehouse_id, page, per_page)

    async def rename(self, warehouse_id: int, name: str) -> WarehouseInfo:
        return await self.logic.rename(warehouse_id, name)

    async def delete(self, warehouse_id: int) -> None:
        await self.logic.delete(warehouse_id)

    async def settings(self, warehouse_id: int) -> WarehouseSettings:
        return await self.logic.settings(warehouse_id)

    async def settings_values(self, warehouse_id: int) -> WarehouseSettingsValues:
        return await self.logic.settings_values(warehouse_id)

    async def settings_redact(self, warehouse_id: int, parametrs: dict) -> WarehouseSettings:
        return await self.logic.settings_redact(warehouse_id, parametrs)

    async def settings_default(self, warehouse_id: int, default: WarehouseSettingDefault) -> WarehouseSettings:
        return await self.logic.settings_default(warehouse_id, default)

    async def access_settings(
        self, warehouse_id: int, member_user_id: int, request: WarehouseAccessOverride | None = None,
    ) -> WarehouseAccessOverride:
        return await self.logic.access_settings(warehouse_id, member_user_id, request)
