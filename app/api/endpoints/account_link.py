from uuid import UUID

from fastapi import APIRouter, Depends, Response

from app.api.depends.account_link import LinkPlatform
from app.api.depends.session import get_session
from app.api.depends.user import UserId
from app.exception import get_exception_codes
from app.service.account_link import AccountLinkService
from app.validate.api.account_link import (
    AccountLinkResponse, ConfirmDiscordAccountLink, ConfirmTelegramAccountLink, CreateAccountLink, CurrentAccountLink,
)


account_link_router = APIRouter(
    prefix='/account-links',
    tags=['account-links'],
    responses=get_exception_codes(types=['account_link']),
)


@account_link_router.post('', status_code=201, response_model=AccountLinkResponse)
async def account_link_create(
    user_id: UserId,
    query: CreateAccountLink,
    platform: LinkPlatform,
    session=Depends(get_session(commit=False)),
):
    return await AccountLinkService(session, user_id, platform).create(query)


@account_link_router.get('/current', response_model=CurrentAccountLink)
async def account_link_current(user_id: UserId, platform: LinkPlatform, session=Depends(get_session(commit=False))):
    return await AccountLinkService(session, user_id, platform).current()


@account_link_router.delete('', status_code=200, response_class=Response)
async def account_link_unlink(user_id: UserId, platform: LinkPlatform, session=Depends(get_session(commit=False))):
    await AccountLinkService(session, user_id, platform).unlink()


@account_link_router.post('/{request_id}/close', response_model=AccountLinkResponse)
async def account_link_close(request_id: UUID, user_id: UserId, platform: LinkPlatform, session=Depends(get_session(commit=False))):
    return await AccountLinkService(session, user_id, platform).close(request_id)


@account_link_router.get('/{request_id}', response_model=AccountLinkResponse)
async def account_link_status(
    user_id: UserId,
    request_id: UUID,
    platform: LinkPlatform,
    session=Depends(get_session(commit=False)),
):
    return await AccountLinkService(session, user_id, platform).status(request_id)


@account_link_router.post('/{request_id}/confirm/discord', response_model=AccountLinkResponse)
async def account_link_confirm_discord(
    user_id: UserId,
    request_id: UUID,
    query: ConfirmDiscordAccountLink,
    platform: LinkPlatform,
    session=Depends(get_session(commit=False)),
):
    return await AccountLinkService(session, user_id, platform).confirm(request_id, 'discord', query)


@account_link_router.post('/{request_id}/confirm/telegram', response_model=AccountLinkResponse)
async def account_link_confirm_telegram(
    user_id: UserId,
    request_id: UUID,
    query: ConfirmTelegramAccountLink,
    platform: LinkPlatform,
    session=Depends(get_session(commit=False)),
):
    return await AccountLinkService(session, user_id, platform).confirm(request_id, 'telegram', query)
