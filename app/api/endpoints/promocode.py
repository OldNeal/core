from fastapi import APIRouter, Depends, Query

from app.api.depends.user import UserId, IsAdmin
from app.api.depends.session import get_session
from app.exception import get_exception_codes
from app.service.promocode import PromoCodeService
from app.validate.api.exception import BaseExceptionResponse
from app.validate.api.promocode import (
    AnswerPromoCodeActivation, AnswerPromoCodes, PromoCodeInfo, QueryPromoCodeActivate,
    QueryPromoCodeCreate, QueryPromoCodeSettings, QueryPromoCodeExists, AnswerPromoCodeExists,
)


promocode_router = APIRouter(
    prefix='/promocode',
    tags=['promocode'],
    responses=get_exception_codes(types=['promocode', 'item', 'base']),
)


@promocode_router.post('/exists', response_model=AnswerPromoCodeExists)
async def promocode_exists(
    user_id: UserId,
    query: QueryPromoCodeExists,
    session=Depends(get_session()),
):
    return await PromoCodeService(session, user_id).exists(query.code)


@promocode_router.put(
    '/create',
    response_model=PromoCodeInfo,
    responses={
        403: {'description': 'Недостаточно прав для создания промокода с эффектами', 'model': BaseExceptionResponse},
        404: {'description': 'Эффект не найден', 'model': BaseExceptionResponse},
        422: {'description': 'Некорректная награда', 'model': BaseExceptionResponse},
    },
)
async def promocode_create(
    user_id: UserId,
    query: QueryPromoCodeCreate,
    session=Depends(get_session()),
    is_admin: IsAdmin = False,
):
    return await PromoCodeService(session, user_id, is_admin=is_admin).create(query)


@promocode_router.post(
    '/list',
    response_model=AnswerPromoCodes,
)
async def promocode_list(
    user_id: UserId,
    page: int | None = Query(None, ge=0),
    per_page: int = Query(5, ge=1),
    session=Depends(get_session()),
):
    return await PromoCodeService(session, user_id).list_owned(page, per_page)


@promocode_router.post(
    '/info',
    response_model=PromoCodeInfo,
)
async def promocode_info(
    user_id: UserId,
    id: int = Query(gt=0),
    session=Depends(get_session()),
):
    return await PromoCodeService(session, user_id).info(id)


@promocode_router.patch(
    '/settings/redact',
    response_model=PromoCodeInfo,
)
async def promocode_settings_redact(
    user_id: UserId,
    query: QueryPromoCodeSettings,
    id: int = Query(gt=0),
    session=Depends(get_session()),
):
    return await PromoCodeService(session, user_id).settings_redact(id, query)


@promocode_router.post(
    '/activate',
    response_model=AnswerPromoCodeActivation,
    responses={
        403: {'description': 'Эффект недоступен', 'model': BaseExceptionResponse},
        404: {'description': 'Эффект или получатель не найден', 'model': BaseExceptionResponse},
        409: {'description': 'Эффект из этого источника уже действует', 'model': BaseExceptionResponse},
        422: {'description': 'Некорректная награда', 'model': BaseExceptionResponse},
    },
)
async def promocode_activate(
    user_id: UserId,
    query: QueryPromoCodeActivate,
    session=Depends(get_session()),
):
    return await PromoCodeService(session, user_id).activate(query.code)
