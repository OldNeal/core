from typing import Annotated

from fastapi import APIRouter, Depends, Header, Path, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.depends.chat import ChatId
from app.api.depends.session import get_session
from app.api.depends.user import IsAdmin, UserId
from app.exception import get_exception_codes
from app.exception.base import UserDontFind
from app.service.buff import BuffService
from app.validate.api.buff import BuffCatalogInfo, BuffGrantInput, BuffGrantInfo, BuffGrantPage, BuffInfo, BuffPage
from app.validate.api.exception import BaseExceptionResponse


buff_router = APIRouter(tags=['buffs'])
ServerId = Annotated[int | None, Header(convert_underscores=False, gt=0, le=2_147_483_647)]
ReadSession = Annotated[AsyncSession, Depends(get_session(commit=False))]
WriteSession = Annotated[AsyncSession, Depends(get_session(), scope='function')]
NOT_FOUND = {404: {'description': 'Эффект или получатель не найден', 'model': BaseExceptionResponse}}


@buff_router.get('/buffs', response_model=BuffPage, responses=get_exception_codes(codes=[UserDontFind.status_code]))
async def buff_list(
    user_id: UserId, chat_id: ChatId, session: ReadSession, server_id: ServerId = None,
    history: bool = False, page: int = Query(0, ge=0), per_page: int = Query(5, ge=1, le=100),
) -> BuffPage:
    return await BuffService(session, user_id).list_user(chat_id, server_id, history, page, per_page)


@buff_router.get('/buffs/{definition}', response_model=BuffInfo, responses=NOT_FOUND)
async def buff_detail(
    definition: Annotated[str, Path(min_length=1, max_length=100)], user_id: UserId,
    chat_id: ChatId, session: ReadSession, server_id: ServerId = None, history: bool = False,
) -> BuffInfo:
    return await BuffService(session, user_id).get_user_buff(definition, chat_id, server_id, history)


@buff_router.post('/admin/buffs/grant', response_model=BuffGrantInfo, responses=NOT_FOUND | {
    403: {'description': 'Системным эффектом нельзя управлять вручную', 'model': BaseExceptionResponse},
    409: {'description': 'Эффект уже действует', 'model': BaseExceptionResponse},
})
async def admin_buff_grant(
    user_id: UserId, query: BuffGrantInput, session: WriteSession, is_admin: IsAdmin = False,
) -> BuffGrantInfo:
    return await BuffService(session, user_id, is_admin).grant(query)


@buff_router.post('/admin/buffs/{grant_id}/revoke', response_model=BuffGrantInfo, responses=NOT_FOUND | {
    403: {'description': 'Системным эффектом нельзя управлять вручную', 'model': BaseExceptionResponse},
})
async def admin_buff_revoke(
    grant_id: Annotated[int, Path(gt=0, le=2_147_483_647)], user_id: UserId,
    session: WriteSession, is_admin: IsAdmin = False,
) -> BuffGrantInfo:
    return await BuffService(session, user_id, is_admin).revoke(grant_id)


@buff_router.get('/admin/buffs', response_model=BuffGrantPage)
async def admin_buff_list(
    user_id: UserId, session: ReadSession, is_admin: IsAdmin = False,
    page: int = Query(0, ge=0), per_page: int = Query(20, ge=1, le=100),
) -> BuffGrantPage:
    return await BuffService(session, user_id, is_admin).grants(page, per_page)


@buff_router.get('/admin/buffs/catalog', response_model=list[BuffCatalogInfo])
async def admin_buff_catalog(user_id: UserId, is_admin: IsAdmin = False) -> list[BuffCatalogInfo]:
    return BuffService(None, user_id, is_admin).catalog()
