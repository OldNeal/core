from fastapi import APIRouter, Depends, Query

from app.api.depends.session import get_session
from app.exception import get_exception_codes
from app.service.promocode import PromoCodeService
from app.validate.api.base import QueryBody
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
    query: QueryPromoCodeExists,
    session=Depends(get_session()),
):
    return await PromoCodeService(session, query.user_id).exists(query.code)


@promocode_router.put(
    '/create',
    response_model=PromoCodeInfo,
)
async def promocode_create(
    query: QueryPromoCodeCreate,
    session=Depends(get_session()),
):
    return await PromoCodeService(session, query.user_id).create(query)


@promocode_router.post(
    '/list',
    response_model=AnswerPromoCodes,
)
async def promocode_list(
    query: QueryBody,
    page: int | None = Query(None, ge=0, description='Номер страницы'),
    per_page: int = Query(5, ge=1, description='Результатов на странице'),
    session=Depends(get_session()),
):
    return await PromoCodeService(session, query.user_id).list_owned(page, per_page)


@promocode_router.post(
    '/info',
    response_model=PromoCodeInfo,
)
async def promocode_info(
    query: QueryBody,
    id: int = Query(gt=0, description='ID промокода'),
    session=Depends(get_session()),
):
    return await PromoCodeService(session, query.user_id).info(id)


@promocode_router.patch(
    '/settings/redact',
    response_model=PromoCodeInfo,
)
async def promocode_settings_redact(
    query: QueryPromoCodeSettings,
    id: int = Query(gt=0, description='ID промокода'),
    session=Depends(get_session()),
):
    return await PromoCodeService(session, query.user_id).settings_redact(id, query)


@promocode_router.post(
    '/activate',
    response_model=AnswerPromoCodeActivation,
)
async def promocode_activate(
    query: QueryPromoCodeActivate,
    session=Depends(get_session()),
):
    return await PromoCodeService(session, query.user_id).activate(query.code)
