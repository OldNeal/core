from typing import Annotated

from fastapi import APIRouter, Depends, Header

from app.api.depends.session import get_session
from app.api.depends.user import UserId
from app.service.action import ActionService
from app.validate.api.action import ActionInfo, AnswerAction, QueryAction


action_router = APIRouter(prefix='/actions', tags=['actions'])


@action_router.get('', response_model=list[ActionInfo])
async def list_actions(user_id: UserId, session=Depends(get_session(commit=False))):
    return await ActionService(session, user_id).list_actions()


@action_router.post('/execute', response_model=AnswerAction)
async def execute_action(
    user_id: UserId,
    query: QueryAction,
    request_id: Annotated[str | None, Header(convert_underscores=False, min_length=1, max_length=200)] = None,
    session=Depends(get_session(), scope='function'),
):
    return await ActionService(session, user_id).execute(query, request_id)
