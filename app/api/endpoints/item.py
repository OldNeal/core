from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, Path, Query
from app.api.chat_response import ChatResponseRoute
from app.api.depends.user import IsAdmin, UserId
from app.api.depends.session import get_session
from app.exception import get_exception_codes
from app.exception.base import BaseExceptionResponse
from app.exception.item import ItemDontFindException
from app.logging.base import botlog
from app.service.item import ItemService
from app.validate.api.item import (
    AnswerInventory,
    AnswerItemChange,
    AnswerItems,
    ItemInfo,
    QueryItemChange,
    QueryItemTransfer,
    QueryItemUse,
)


item_router = APIRouter(
    route_class=ChatResponseRoute,
    prefix='/item',
    tags=['item'],
    responses=get_exception_codes(types=['item']),
)


async def _change_item(
    query: QueryItemChange | QueryItemTransfer,
    user_id: int,
    session,
    action: Literal['give', 'take', 'transfer'],
    *,
    is_admin: bool = False,
    notify_recipient: bool = True,
):
    service = ItemService(
        session,
        user_id,
        purpose_user_id=query.purpose_user_id,
        is_admin=is_admin,
    )
    operation = {'give': service.give, 'take': service.take, 'transfer': service.transfer}[action]
    if action == 'transfer':
        result = await operation(query.item_id, query.quantity)
    else:
        result = await operation(query.item_id, query.quantity, notify_recipient=notify_recipient)
    await session.commit()
    botlog.item_change(
        action,
        user_id=result.user.user_id,
        purpose_user_id=result.purpose.user_id,
        item_id=result.item.item_id,
        item_name=result.item.name,
        quantity=query.quantity,
        remaining=result.item.quantity,
    )
    return result


@item_router.post('/give', response_model=AnswerItemChange)
async def item_give(
    user_id: UserId,
    query: QueryItemChange,
    is_admin: IsAdmin = False,
    notify_recipient: Annotated[bool, Header(convert_underscores=False)] = True,
    session=Depends(get_session(commit=False), scope='function'),
):
    return await _change_item(
        query, user_id, session, 'give', is_admin=is_admin, notify_recipient=notify_recipient,
    )


@item_router.post('/take', response_model=AnswerItemChange)
async def item_take(
    user_id: UserId,
    query: QueryItemChange,
    is_admin: IsAdmin = False,
    notify_recipient: Annotated[bool, Header(convert_underscores=False)] = True,
    session=Depends(get_session(commit=False), scope='function'),
):
    return await _change_item(
        query, user_id, session, 'take', is_admin=is_admin, notify_recipient=notify_recipient,
    )


@item_router.post('/transfer', response_model=AnswerItemChange, responses={
    400: {'model': BaseExceptionResponse, 'description': 'Ошибка валидации'},
    437: {'model': BaseExceptionResponse, 'description': ItemDontFindException.default_message},
})
async def item_transfer(
    user_id: UserId,
    query: QueryItemTransfer,
    session=Depends(get_session(commit=False), scope='function'),
):
    return await _change_item(query, user_id, session, 'transfer')


@item_router.post('/use', response_model=AnswerItemChange, responses={
    432: {'model': BaseExceptionResponse, 'description': 'Пользователь не найден'},
    437: {'model': BaseExceptionResponse, 'description': ItemDontFindException.default_message},
})
async def item_use(
    user_id: UserId,
    query: QueryItemUse,
    request_id: Annotated[str | None, Header(convert_underscores=False, min_length=1, max_length=200)] = None,
    session=Depends(get_session(), scope='function'),
):
    return await ItemService(session, user_id, purpose_user_id=query.purpose_user_id).use(query, request_id)


@item_router.post('/inventory', response_model=AnswerInventory)
async def item_inventory(
    user_id: UserId,
    purpose_user_id: int | None = Query(None),
    page: int | None = Query(None, ge=0),
    per_page: int = Query(5, ge=1),
    search: str | None = Query(None),
    session=Depends(get_session()),
):
    return await ItemService(
        session,
        user_id,
        purpose_user_id=purpose_user_id,
    ).inventory(page, per_page, search)


@item_router.get('/list', response_model=AnswerItems)
async def item_list(
    page: int | None = Query(None, ge=0),
    per_page: int = Query(5, ge=1),
    search: str | None = Query(None),
    session=Depends(get_session()),
):
    return await ItemService(session).list_items(page, per_page, search)


@item_router.get('/{item_id}', response_model=ItemInfo)
async def item_info(
    item_id: int = Path(gt=0),
    session=Depends(get_session()),
):
    return await ItemService(session).get_item(item_id)

@item_router.post('/inventory/item', response_model=ItemInfo)
async def item_inventory_info(
    user_id: UserId,
    item_id: int = Query(gt=0, alias='id'),
    session=Depends(get_session()),
):
    return await ItemService(session, user_id).get_inventory_item(item_id)
