from fastapi import APIRouter, Depends, Query

from app.api.chat_response import ChatResponseRoute
from app.api.depends.session import get_session
from app.api.depends.user import UserId
from app.exception.base import UserDontFind
from app.exception.shop import ShopOfferNotFound, ShopPurchaseRejected, ShopUnavailable
from app.service.shop import ShopService
from app.validate.api.shop import Code, ShopAvailability, ShopBuy, ShopOffer, ShopOfferPage, ShopPurchase

shop_router = APIRouter(
    prefix='/shop',
    tags=['shop'],
    route_class=ChatResponseRoute,
    responses={
        error.status_code: {'model': error.model_response, 'description': error.default_message}
        for error in (UserDontFind, ShopUnavailable)
    },
)

NOT_FOUND = {ShopOfferNotFound.status_code: {
    'model': ShopOfferNotFound.model_response, 'description': ShopOfferNotFound.default_message,
}}


@shop_router.get('/list', response_model=list[ShopOffer])
async def shop_list(user_id: UserId, session=Depends(get_session(commit=False))):
    return await ShopService(session, user_id).list_offers()


@shop_router.get('/pages', response_model=ShopOfferPage)
async def shop_pages(user_id: UserId, page: int = Query(0, ge=0), per_page: int = Query(8, ge=1, le=100),
                     session=Depends(get_session(commit=False))):
    return await ShopService(session, user_id).offers_page(page, per_page)


@shop_router.get('/{code}', response_model=ShopOffer, responses=NOT_FOUND)
async def shop_offer(code: Code, user_id: UserId, session=Depends(get_session(commit=False))):
    return await ShopService(session, user_id).get_offer(code)


@shop_router.get('/{code}/availability', response_model=ShopAvailability, responses=NOT_FOUND)
async def shop_availability(code: Code, user_id: UserId, session=Depends(get_session(commit=False))):
    return (await ShopService(session, user_id).get_offer(code)).availability


@shop_router.post(
    '/{code}/buy',
    response_model=ShopPurchase,
    responses=NOT_FOUND | {ShopPurchaseRejected.status_code: {
        'model': ShopPurchaseRejected.model_response, 'description': ShopPurchaseRejected.default_message,
    }},
)
async def shop_buy(
    code: Code, query: ShopBuy, user_id: UserId,
    session=Depends(get_session(), scope='function'),
):
    return await ShopService(session, user_id).buy(code, query)
