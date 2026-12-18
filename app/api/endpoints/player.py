from fastapi import APIRouter, Depends
from app.api.endpoints.question import question_router
from app.api.depends.session import get_session
from app.api.depends.user import UserId
from app.exception import get_exception_codes
from app.exception.base import UserDontFind
from app.service.player import PlayerService
from app.validate.api.player import PlayerCard

player_router = APIRouter(prefix='/player', responses=get_exception_codes(types=[]))
player_router.include_router(question_router)


@player_router.get('', response_model=PlayerCard, tags=['player'], operation_id='player_card',
                   responses=get_exception_codes(codes=[UserDontFind.status_code]))
async def player_card(user_id: UserId, session=Depends(get_session(commit=False))) -> PlayerCard:
    return await PlayerService(session, user_id=user_id).card()
