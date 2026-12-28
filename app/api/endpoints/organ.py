from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, Response
from pydantic import AwareDatetime
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.chat_response import ChatResponseRoute
from app.api.depends.session import get_session
from app.api.depends.user import UserId
from app.exception import get_exception_codes
from app.exception.base import PageDontFindError
from app.exception.item import ItemDontFindException, ItemQuantityException, ItemTransferUnavailableException
from app.exception.organ import (
    OrganWarehousesNotEmptyError,
    WarehouseNotEmptyError,
    WarehouseNotFoundError,
    OrganApplicationAlreadyExistsError,
    OrganApplicationNotFoundError,
    OrganApplicationsDisabledError,
    OrganEventNotFoundError,
    OrganChronicleAlreadyRestoredError,
    OrganOpenForEntryError,
)
from app.service.organ import OrganService, WarehouseService
from app.service.buff import BuffService
from app.validate.api.buff import BuffPage
from app.validate.api.organ import (
    WarehouseAccessOverride,
    WarehouseContents,
    WarehouseInfo,
    WarehouseName,
    QueryWarehouseSettingDefault,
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
    AnswerOrganQuest,
    AnswerOrganQuestRanking,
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
    OrganApplication,
    OrganApplicationScope,
    OrganEvent,
    OrganEventType,
    OrganInvitation,
    OrganInvitationScope,
    QueryOrganAnnouncement,
    QueryOrganSetting,
    QueryOrganSettingDefault,
)

organ_router = APIRouter(
    prefix='/organ',
    tags=['organ'],
    responses=get_exception_codes(types=['organ', 'setting']),
    route_class=ChatResponseRoute,
)


@organ_router.get('/buffs', response_model=BuffPage)
async def organ_buffs(
    user_id: UserId, session: Annotated[AsyncSession, Depends(get_session(commit=False))],
    history: bool = False, page: int = Query(0, ge=0), per_page: int = Query(5, ge=1, le=100),
) -> BuffPage:
    return await BuffService(session, user_id).list_organ(history, page, per_page)


application_router = APIRouter(
    prefix='/applications',
    route_class=ChatResponseRoute,
    responses={
        error.status_code: {'description': error.default_message, 'model': error.model_response}
        for error in (OrganApplicationNotFoundError, OrganApplicationAlreadyExistsError, OrganApplicationsDisabledError)
    },
)
page_not_found_response = {
    PageDontFindError.status_code: {
        'description': PageDontFindError.default_message,
        'model': PageDontFindError.model_response,
    },
}

Session = Annotated[AsyncSession, Depends(get_session())]
ReadSession = Annotated[AsyncSession, Depends(get_session(commit=False))]
ReadSessionBeforeResponse = Annotated[AsyncSession, Depends(get_session(commit=False), scope='function')]
WriteSessionBeforeResponse = Annotated[AsyncSession, Depends(get_session(), scope='function')]


@organ_router.get('/quest', response_model=AnswerOrganQuest)
async def organ_quest(user_id: UserId, session: WriteSessionBeforeResponse):
    return await OrganService(session, user_id).quest()


@organ_router.get('/quest/ranking', response_model=AnswerOrganQuestRanking | None, responses=page_not_found_response)
async def organ_quest_ranking(
    user_id: UserId,
    session: WriteSessionBeforeResponse,
    weeks_ago: Annotated[int, Query(ge=0, le=5200)] = 0,
    page: Annotated[int, Query(ge=0)] = 0,
    per_page: Annotated[int, Query(ge=1, le=100)] = 10,
):
    return await OrganService(session, user_id).quest_ranking(weeks_ago, page, per_page)


@organ_router.get('/chronicle', response_model=AnswerOrganChronicle, responses=page_not_found_response)
async def organ_chronicle(
    user_id: UserId,
    session: ReadSession,
    organ_id: Annotated[int | None, Query(gt=0, le=2_147_483_647, description='По умолчанию своя организация')] = None,
    page: Annotated[int, Query(ge=0)] = 0,
    per_page: Annotated[int, Query(ge=1, le=100)] = 20,
    event_type: Annotated[OrganEventType | None, Query()] = None,
    participant_id: Annotated[int | None, Query(gt=0, le=2_147_483_647, description='ID автора или цели события')] = None,
    occurred_from: Annotated[AwareDatetime | None, Query(description='Начало периода включительно')] = None,
    occurred_before: Annotated[AwareDatetime | None, Query(description='Конец периода исключительно')] = None,
) -> AnswerOrganChronicle:
    return await OrganService(session, user_id, organ_id=organ_id).chronicle(
        page, per_page, event_type,
        participant_id=participant_id, occurred_from=occurred_from, occurred_before=occurred_before,
    )


@organ_router.post(
    '/chronicle/restore',
    response_model=OrganChronicleRestoreResult,
    responses={
        409: {
            'description': OrganChronicleAlreadyRestoredError.default_message,
            'model': OrganChronicleAlreadyRestoredError.model_response,
        },
    },
)
async def organ_chronicle_restore(user_id: UserId, session: WriteSessionBeforeResponse) -> OrganChronicleRestoreResult:
    """Однократно восстановить летопись своей организации из серверных логов. Доступно главе."""
    return await OrganService(session, user_id).restore_chronicle()


@organ_router.get(
    '/chronicle/{event_id}',
    response_model=OrganEvent,
    responses={
        OrganEventNotFoundError.status_code: {
            'description': OrganEventNotFoundError.default_message,
            'model': OrganEventNotFoundError.model_response,
        },
    },
)
async def organ_chronicle_event(
    user_id: UserId,
    event_id: Annotated[int, Path(gt=0, le=2**63 - 1)],
    session: ReadSession,
    organ_id: Annotated[int | None, Query(gt=0, le=2_147_483_647, description='По умолчанию своя организация')] = None,
) -> OrganEvent:
    return await OrganService(session, user_id, organ_id=organ_id).chronicle_event(event_id)


@organ_router.post('/member', response_model=AnswerMemberInfo)
async def organ_member(
    user_id: UserId,
    session: Session,
    purpose_user_id: Annotated[int | None, Query()] = None,
) -> AnswerMemberInfo:
    return await OrganService(session, user_id, purpose_user_id=purpose_user_id).member()


@organ_router.get('/search', response_model=AnswerAllOrganInfo)
async def organ_search(
    name: Annotated[str, Query()],
    session: Session,
    page: Annotated[int | None, Query(ge=0)] = None,
    per_page: Annotated[int, Query(ge=1)] = 5,
    applications_only: bool = False,
) -> AnswerAllOrganInfo:
    return await OrganService(session).search(name, page, per_page, applications_only=applications_only)


@organ_router.post('/info', response_model=AnswerOrganInfo)
async def organ_info(
    user_id: UserId,
    session: Session,
    id: Annotated[int | None, Query()] = None,
    member_user_id: Annotated[int | None, Query()] = None,
) -> AnswerOrganInfo:
    return await OrganService(session, user_id, purpose_user_id=member_user_id, organ_id=id).info()


@organ_router.post('/info/members', response_model=AnswerOrganInfoMembers)
async def organ_info_members(
    user_id: UserId,
    session: Session,
    id: Annotated[int | None, Query()] = None,
    member_user_id: Annotated[int | None, Query()] = None,
    page: Annotated[int | None, Query(ge=0)] = None,
    per_page: Annotated[int, Query(ge=1)] = 5,
) -> AnswerOrganInfoMembers:
    return await OrganService(
        session,
        user_id,
        purpose_user_id=member_user_id,
        organ_id=id,
    ).members(page, per_page)


@organ_router.post('/info/description', response_model=AnswerOrganInfoDescription)
async def organ_info_description(
    user_id: UserId,
    session: Session,
    id: Annotated[int | None, Query()] = None,
    member_user_id: Annotated[int | None, Query()] = None,
) -> AnswerOrganInfoDescription:
    return await OrganService(session, user_id, purpose_user_id=member_user_id, organ_id=id).description()


@organ_router.get('/list', response_model=AnswerAllOrganInfo)
async def organ_list(
    session: Session,
    page: Annotated[int | None, Query(ge=0)] = None,
    per_page: Annotated[int, Query(ge=1)] = 5,
    applications_only: bool = False,
) -> AnswerAllOrganInfo:
    return await OrganService(session).list(page, per_page, applications_only=applications_only)


@organ_router.get('/top/members', response_model=AnswerAllOrganInfo)
async def organ_top_members(
    session: Session,
    page: Annotated[int | None, Query(ge=0)] = None,
    per_page: Annotated[int, Query(ge=1)] = 5,
) -> AnswerAllOrganInfo:
    return await OrganService(session).organ_top_members(page, per_page)


@organ_router.get('/top/days', response_model=AnswerAllOrganInfo)
async def organ_top_days(
    session: Session,
    page: Annotated[int | None, Query(ge=0)] = None,
    per_page: Annotated[int, Query(ge=1)] = 5,
) -> AnswerAllOrganInfo:
    return await OrganService(session).organ_top_days(page, per_page)


@organ_router.put('/login', response_model=AnswerOrganInfo)
async def organ_login(
    user_id: UserId,
    id: Annotated[int, Query()],
    session: WriteSessionBeforeResponse,
) -> AnswerOrganInfo:
    return await OrganService(session, user_id, organ_id=id).login()


@organ_router.get('/announcements/access', response_model=AnswerOrganAnnouncementAccess)
async def organ_announcement_access(user_id: UserId, session: ReadSession) -> AnswerOrganAnnouncementAccess:
    return await OrganService(session, user_id).announcement_access()


@organ_router.post('/announcements', status_code=202, response_model=AnswerOrganAnnouncement)
async def organ_announcement_send(
    user_id: UserId, query: QueryOrganAnnouncement, session: ReadSessionBeforeResponse,
) -> AnswerOrganAnnouncement:
    return await OrganService(session, user_id).send_announcement(query.text)


@organ_router.post('/invitations', status_code=201, response_model=OrganInvitation)
async def organ_invitation_create(
    user_id: UserId,
    purpose_user_id: Annotated[int, Query(gt=0, le=2_147_483_647, description='Внутренний ID получателя')],
    session: WriteSessionBeforeResponse,
) -> OrganInvitation:
    return await OrganService(session, user_id, purpose_user_id=purpose_user_id).create_invitation()


@organ_router.get(
    '/invitations',
    response_model=AnswerOrganInvitations,
    responses=page_not_found_response,
)
async def organ_invitation_list(
    user_id: UserId,
    session: ReadSession,
    scope: Annotated[
        OrganInvitationScope, Query(description='Входящие, отправленные или приглашения своей организации'),
    ] = 'incoming',
    page: Annotated[int, Query(ge=0)] = 0,
    per_page: Annotated[int, Query(ge=1, le=100)] = 20,
) -> AnswerOrganInvitations:
    return await OrganService(session, user_id).list_invitations(scope, page, per_page)


@organ_router.get('/invitations/{invitation_id}', response_model=OrganInvitation)
async def organ_invitation_get(
    user_id: UserId,
    invitation_id: UUID,
    session: ReadSession,
) -> OrganInvitation:
    return await OrganService(session, user_id).get_invitation(invitation_id)


@organ_router.post('/invitations/{invitation_id}/accept', response_model=AnswerOrganInfo)
async def organ_invitation_accept(
    user_id: UserId,
    invitation_id: UUID,
    session: WriteSessionBeforeResponse,
) -> AnswerOrganInfo:
    return await OrganService(session, user_id).accept_invitation(invitation_id)


@organ_router.post('/invitations/{invitation_id}/decline', status_code=204, response_class=Response)
async def organ_invitation_decline(
    user_id: UserId,
    invitation_id: UUID,
    session: WriteSessionBeforeResponse,
) -> None:
    await OrganService(session, user_id).decline_invitation(invitation_id)


@organ_router.delete('/invitations/{invitation_id}', status_code=204, response_class=Response)
async def organ_invitation_revoke(
    user_id: UserId,
    invitation_id: UUID,
    session: WriteSessionBeforeResponse,
) -> None:
    await OrganService(session, user_id).revoke_invitation(invitation_id)


@application_router.post(
    '', status_code=201, response_model=OrganApplication,
    responses={
        OrganOpenForEntryError.status_code: {
            'description': OrganOpenForEntryError.default_message,
            'model': OrganOpenForEntryError.model_response,
        },
    },
)
async def organ_application_create(
    user_id: UserId,
    organ_id: Annotated[int, Query(gt=0, le=2_147_483_647, description='ID организации')],
    session: WriteSessionBeforeResponse,
) -> OrganApplication:
    return await OrganService(session, user_id, organ_id=organ_id).create_application()


@application_router.get('', response_model=AnswerOrganApplications, responses=page_not_found_response)
async def organ_application_list(
    user_id: UserId,
    session: ReadSession,
    scope: Annotated[OrganApplicationScope, Query(description='Свои заявки или заявки в свою организацию')] = 'outgoing',
    page: Annotated[int, Query(ge=0)] = 0,
    per_page: Annotated[int, Query(ge=1, le=100)] = 20,
) -> AnswerOrganApplications:
    return await OrganService(session, user_id).list_applications(scope, page, per_page)


@application_router.get('/{application_id}', response_model=OrganApplication)
async def organ_application_get(
    user_id: UserId,
    application_id: UUID,
    session: ReadSession,
) -> OrganApplication:
    return await OrganService(session, user_id).get_application(application_id)


@application_router.post('/{application_id}/accept', response_model=AnswerOrganInfo)
async def organ_application_accept(
    user_id: UserId,
    application_id: UUID,
    session: WriteSessionBeforeResponse,
) -> AnswerOrganInfo:
    return await OrganService(session, user_id).accept_application(application_id)


@application_router.post('/{application_id}/decline', status_code=204, response_class=Response)
async def organ_application_decline(
    user_id: UserId,
    application_id: UUID,
    session: WriteSessionBeforeResponse,
) -> None:
    await OrganService(session, user_id).decline_application(application_id)


@application_router.delete('/{application_id}', status_code=204, response_class=Response)
async def organ_application_revoke(
    user_id: UserId,
    application_id: UUID,
    session: WriteSessionBeforeResponse,
) -> None:
    await OrganService(session, user_id).revoke_application(application_id)


organ_router.include_router(application_router)
warehouse_router = APIRouter(
    prefix='/warehouses',
    tags=['warehouse'],
    responses=get_exception_codes(codes=[458, 460]) | {
        404: {'description': WarehouseNotFoundError.default_message, 'model': WarehouseNotFoundError.model_response},
    },
)
WarehouseId = Annotated[int, Path(gt=0, le=2_147_483_647)]
MemberUserId = Annotated[int, Path(gt=0, le=2_147_483_647)]


@warehouse_router.get('')
async def warehouse_list(user_id: UserId, session: ReadSession) -> list[WarehouseInfo]:
    return await WarehouseService(session, user_id).list()


@warehouse_router.post('', status_code=201)
async def warehouse_create(user_id: UserId, session: WriteSessionBeforeResponse, request: WarehouseName) -> WarehouseInfo:
    return await WarehouseService(session, user_id).create(request.name)


@warehouse_router.post(
    '/transfer',
    responses={
        error.status_code: {'description': error.default_message, 'model': error.model_response}
        for error in (ItemDontFindException, ItemQuantityException, ItemTransferUnavailableException)
    },
)
async def warehouse_transfer(
    user_id: UserId, session: WriteSessionBeforeResponse, request: WarehouseTransfer,
) -> WarehouseTransferResult:
    return await WarehouseService(session, user_id).transfer(request)


@warehouse_router.get('/{warehouse_id}', responses=page_not_found_response)
async def warehouse_contents(
    user_id: UserId,
    session: ReadSession,
    warehouse_id: WarehouseId,
    page: Annotated[int, Query(ge=0)] = 0,
    per_page: Annotated[int, Query(ge=1, le=100)] = 20,
) -> WarehouseContents:
    return await WarehouseService(session, user_id).contents(warehouse_id, page, per_page)


@warehouse_router.patch('/{warehouse_id}')
async def warehouse_rename(
    user_id: UserId, session: WriteSessionBeforeResponse, warehouse_id: WarehouseId, request: WarehouseName,
) -> WarehouseInfo:
    return await WarehouseService(session, user_id).rename(warehouse_id, request.name)


@warehouse_router.delete(
    '/{warehouse_id}',
    status_code=204,
    response_class=Response,
    responses={409: {'description': WarehouseNotEmptyError.default_message, 'model': WarehouseNotEmptyError.model_response}},
)
async def warehouse_delete(user_id: UserId, session: WriteSessionBeforeResponse, warehouse_id: WarehouseId) -> None:
    await WarehouseService(session, user_id).delete(warehouse_id)


@warehouse_router.get('/{warehouse_id}/settings')
async def warehouse_settings(
    user_id: UserId, session: ReadSession, warehouse_id: WarehouseId,
) -> WarehouseSettings:
    """Вернуть группы и метаданные настроек склада. Доступно главе."""
    return await WarehouseService(session, user_id).settings(warehouse_id)


@warehouse_router.get('/{warehouse_id}/settings/values')
async def warehouse_settings_values(
    user_id: UserId, session: ReadSession, warehouse_id: WarehouseId,
) -> WarehouseSettingsValues:
    """Вернуть значения настроек склада. Null в правах означает наследование."""
    return await WarehouseService(session, user_id).settings_values(warehouse_id)


@warehouse_router.patch('/{warehouse_id}/settings/redact', responses=get_exception_codes(types=['setting']))
async def warehouse_settings_redact(
    user_id: UserId, session: WriteSessionBeforeResponse, warehouse_id: WarehouseId, query: QueryOrganSetting,
) -> WarehouseSettings:
    """Изменить указанные параметры склада. Доступно главе."""
    return await WarehouseService(session, user_id).settings_redact(warehouse_id, query.parametrs)


@warehouse_router.patch('/{warehouse_id}/settings/default')
async def warehouse_settings_default(
    user_id: UserId, session: WriteSessionBeforeResponse, warehouse_id: WarehouseId, query: QueryWarehouseSettingDefault,
) -> WarehouseSettings:
    """Сбросить параметр, группу или все сбрасываемые параметры склада. Доступно главе."""
    return await WarehouseService(session, user_id).settings_default(warehouse_id, query.to_default)


@warehouse_router.get('/{warehouse_id}/access/{member_user_id}', responses=get_exception_codes(codes=[463]))
async def warehouse_access_get(
    user_id: UserId, session: ReadSession, warehouse_id: WarehouseId, member_user_id: MemberUserId,
) -> WarehouseAccessOverride:
    return await WarehouseService(session, user_id).access_settings(warehouse_id, member_user_id)


@warehouse_router.put('/{warehouse_id}/access/{member_user_id}', responses=get_exception_codes(codes=[463]))
async def warehouse_access_replace(
    user_id: UserId,
    session: WriteSessionBeforeResponse,
    warehouse_id: WarehouseId,
    member_user_id: MemberUserId,
    request: WarehouseAccessOverride,
) -> WarehouseAccessOverride:
    return await WarehouseService(session, user_id).access_settings(warehouse_id, member_user_id, request)


organ_router.include_router(warehouse_router)


@organ_router.post('/exit', response_model=AnswerOrganInfo)
async def organ_exit(
    user_id: UserId,
    session: WriteSessionBeforeResponse,
) -> AnswerOrganInfo:
    return await OrganService(session, user_id).exit()


@organ_router.put('/create', response_model=AnswerOrganInfo)
async def organ_create(
    user_id: UserId,
    name: Annotated[str, Query()],
    session: WriteSessionBeforeResponse,
) -> AnswerOrganInfo:
    return await OrganService(session, user_id).create(name)


@organ_router.patch(
    '/delete', response_model=dict,
    responses={409: {
        'description': OrganWarehousesNotEmptyError.default_message,
        'model': OrganWarehousesNotEmptyError.model_response,
    }},
)
async def organ_delete(
    user_id: UserId,
    id: Annotated[int, Query()],
    session: WriteSessionBeforeResponse,
) -> dict:
    return await OrganService(session, user_id, organ_id=id).delete()


@organ_router.post('/settings', response_model=AnswerOrganSetting)
async def organ_settings(
    user_id: UserId,
    session: Session,
) -> AnswerOrganSetting:
    return await OrganService(session, user_id).settings()


@organ_router.post('/settings/values', response_model=AnswerOrganSettingValues)
async def organ_settings_values(
    user_id: UserId,
    session: Session,
) -> AnswerOrganSettingValues:
    return await OrganService(session, user_id).settings_values()


@organ_router.patch('/settings/redact', response_model=AnswerOrganSetting)
async def organ_settings_redact(
    user_id: UserId,
    query: QueryOrganSetting,
    session: WriteSessionBeforeResponse,
) -> AnswerOrganSetting:
    return await OrganService(session, user_id).settings_redact(query.parametrs)


@organ_router.patch('/settings/default', response_model=AnswerOrganSetting)
async def organ_settings_default(
    user_id: UserId,
    query: QueryOrganSettingDefault,
    session: WriteSessionBeforeResponse,
) -> AnswerOrganSetting:
    return await OrganService(session, user_id).settings_default(query.to_default)


@organ_router.post('/capture', response_model=AnswerOrganInfo)
async def organ_capture(
    user_id: UserId,
    session: WriteSessionBeforeResponse,
) -> AnswerOrganInfo:
    return await OrganService(session, user_id).capture()


@organ_router.patch('/uprank', response_model=AnswerRedactRank)
async def organ_uprank(
    user_id: UserId,
    purpose_user_id: Annotated[int, Query()],
    session: WriteSessionBeforeResponse,
    rank: Annotated[int | None, Query()] = None,
) -> AnswerRedactRank:
    return await OrganService(session, user_id, purpose_user_id=purpose_user_id).uprank(rank)


@organ_router.patch('/downrank', response_model=AnswerRedactRank)
async def organ_downrank(
    user_id: UserId,
    purpose_user_id: Annotated[int, Query()],
    session: WriteSessionBeforeResponse,
    rank: Annotated[int | None, Query()] = None,
) -> AnswerRedactRank:
    return await OrganService(session, user_id, purpose_user_id=purpose_user_id).downrank(rank)


@organ_router.post('/kick', response_model=AnswerOrganInfo)
async def organ_kick(
    user_id: UserId,
    purpose_user_id: Annotated[int, Query()],
    session: WriteSessionBeforeResponse,
) -> AnswerOrganInfo:
    return await OrganService(session, user_id, purpose_user_id=purpose_user_id).kick()


@organ_router.patch('/titul/redact', response_model=AnswerRedactTitul)
async def organ_titul_redact(
    user_id: UserId,
    purpose_user_id: Annotated[int, Query()],
    titul: Annotated[str, Query()],
    session: WriteSessionBeforeResponse,
) -> AnswerRedactTitul:
    return await OrganService(session, user_id, purpose_user_id=purpose_user_id).titul_redact(titul)


@organ_router.post('/titul/delete', response_model=AnswerRedactTitul)
async def organ_titul_delete(
    user_id: UserId,
    purpose_user_id: Annotated[int, Query()],
    session: WriteSessionBeforeResponse,
) -> AnswerRedactTitul:
    return await OrganService(session, user_id, purpose_user_id=purpose_user_id).titul_delete()


@organ_router.post('/give', response_model=AnswerOrganGive)
async def organ_give(
    user_id: UserId,
    purpose_user_id: Annotated[int, Query()],
    session: WriteSessionBeforeResponse,
) -> AnswerOrganGive:
    return await OrganService(session, user_id, purpose_user_id=purpose_user_id).give()
