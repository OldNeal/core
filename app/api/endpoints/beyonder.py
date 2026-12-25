from fastapi import APIRouter, Depends, Query, Path
from app.validate.api.beyonder import (
                                       PromotionPreview,
                                       AnswerTimeInfo, 
                                       AnswerTimeReplace, 
                                       AnswerTimeRedact, 
                                       AnswerRedactSeq,
                                       AnswerBody,
                                       AnswerBeyonderInfo,
                                       AnswerMeditation,
                                       AnswerBeyonderList,
                                       AnswerBeyonderSistemInfo,
                                       AnswerStudyMethodAction,
                                       AdvancementEntry,
                                       AdvancementHistory,
                                       AdvancementRestoreResult,
                                       CreateAdvancement)
from app.api.chat_response import ChatResponseRoute
from app.api.depends.user import IsAdmin, UserId
from app.api.depends.session import get_session
from app.service.beyonder import BeyonderService
from datetime import datetime, timedelta
from app.exception import get_exception_codes
from app.exception.beyonder import AdvancementAlreadyRestored
from app.exception.base import UserDontFind
from app.validate.api.exception import BaseExceptionResponse

beyonder_router = APIRouter(prefix='/beyonder', tags=['beyonder'], responses=get_exception_codes(types=['beyonder', 'wiki']), route_class=ChatResponseRoute)

@beyonder_router.get('/info', response_model=AnswerBeyonderInfo)
async def beyonder_info(
                user_id: UserId,
                session = Depends(get_session())
                ):
    return await BeyonderService(session, user_id=user_id).info()

@beyonder_router.post('/meditate', response_model=AnswerMeditation)
async def beyonder_meditate(
    user_id: UserId,
    points: int = Query(gt=0, description='Сколько очков безумия снять'),
    session=Depends(get_session()),
):
    return await BeyonderService(session, user_id=user_id).meditate(points)


@beyonder_router.put('/drink', response_model=AnswerRedactSeq)
async def beyonder_drink(
                user_id: UserId,
                purpose_user_id: int = Query(None),
                path_name: str | None = Query(None),
                path_id: int | None = Query(None),
                seq: int = Query(9),
                is_admin: IsAdmin = False,
                session = Depends(get_session())
                ):
    return await BeyonderService(session, user_id, purpose_user_id, is_admin).drink(path_name, path_id, seq)

@beyonder_router.get('/upseq/preview', response_model=PromotionPreview)
async def beyonder_upseq_preview(
    user_id: UserId, path_name: str | None = None, seq: int | None = None,
    is_admin: IsAdmin = False, session=Depends(get_session()),
):
    return await BeyonderService(session, user_id, is_admin=is_admin).logic.promotion_preview(path_name, seq)


@beyonder_router.patch('/upseq', response_model=AnswerRedactSeq)
async def beyonder_upseq(
                user_id: UserId,
                purpose_user_id: int = Query(None),
                path_name: str | None = Query(None),
                seq: int = Query(None),
                is_admin: IsAdmin = False,
                session = Depends(get_session())
                ):
    return await BeyonderService(session, user_id, purpose_user_id, is_admin).upseq(seq, path_name)

@beyonder_router.patch('/downseq', response_model=AnswerRedactSeq)
async def beyonder_dowseq(
                 user_id: UserId,
                 purpose_user_id: int = Query(None),
                 path_name: str | None = Query(None),
                 seq: int = Query(None),
                 is_admin: IsAdmin = False,
                 session = Depends(get_session())
                 ):
    return await BeyonderService(session, user_id, purpose_user_id, is_admin).downseq(seq, path_name)

@beyonder_router.get('/sistem/info', response_model=AnswerBeyonderSistemInfo)
async def beyonder_sistem_info(
                session = Depends(get_session())
                ):
    return await BeyonderService(session).sistem_info()

@beyonder_router.get('/time/info', response_model=AnswerTimeInfo)
async def beyonder_time_info(
                   user_id: UserId,
                   to_raise: bool = Query(False),
                   session = Depends(get_session())
                   ):
    return await BeyonderService(session, user_id).time_info(to_raise)

@beyonder_router.patch('/time/replace', response_model=AnswerTimeReplace)
async def beyonder_time_replace(
                   user_id: UserId,
                   purpose_user_id: int = Query(None),
                   date: str = Query(),
                   is_admin: IsAdmin = False,
                   session = Depends(get_session())
                   ):
    return await BeyonderService(session, user_id, purpose_user_id, is_admin).replace_time(datetime.fromisoformat(date))

@beyonder_router.patch('/time/redact', response_model=AnswerTimeRedact)
async def beyonder_time_redact(
                   user_id: UserId,
                   purpose_user_id: int = Query(None),
                   seconds: float = Query(),
                   operator: str = Query(),
                   is_admin: IsAdmin = False,
                   session = Depends(get_session())
                   ):
    return await BeyonderService(session, user_id, purpose_user_id, is_admin).edit_time(timedelta(seconds=seconds), operator)

@beyonder_router.post('/kill', response_model=AnswerBody)
async def beyonder_kill(
                   user_id: UserId,
                   purpose_user_id: int = Query(None),
                   is_admin: IsAdmin = False,
                   session = Depends(get_session())
                   ):
    return await BeyonderService(session, user_id, purpose_user_id, is_admin).kill()

@beyonder_router.post('/method_action/study', response_model=AnswerStudyMethodAction)
async def beyonder_study_method_action(
                   user_id: UserId,
                   points: int = Query(ge=0),
                   session = Depends(get_session())
                   ):
    return await BeyonderService(session, user_id).study_method_action(points)

@beyonder_router.get('/list', response_model=AnswerBeyonderList)
async def beyonder_list(
                   path_id: int = Query(),
                   page: int | None = Query(None, ge=0),
                   per_page: int = Query(5, ge=1),
                   session = Depends(get_session())
                   ):
    return await BeyonderService(session).list(path_id, page, per_page)

@beyonder_router.get(
    '/history/{purpose_user_id}',
    response_model=AdvancementHistory,
)
async def advancement_history(
    purpose_user_id: int = Path(gt=0, le=2_147_483_647),
    page: int = Query(0, ge=0),
    per_page: int = Query(20, ge=1, le=100),
    session=Depends(get_session(commit=False)),
) -> AdvancementHistory:
    return await BeyonderService(session, purpose_user_id=purpose_user_id).advancement_history(page, per_page)


@beyonder_router.post(
    '/history/restore',
    response_model=AdvancementRestoreResult,
    responses={
        UserDontFind.status_code: {
            'description': UserDontFind.default_message,
            'model': BaseExceptionResponse,
        },
        AdvancementAlreadyRestored.status_code: {
            'description': AdvancementAlreadyRestored.default_message,
            'model': BaseExceptionResponse,
        },
    },
)
async def advancement_restore(
    user_id: UserId,
    session=Depends(get_session(), scope='function'),
) -> AdvancementRestoreResult:
    return await BeyonderService(session, user_id).restore_advancement()


@beyonder_router.post('/history/restore-all', response_model=AdvancementRestoreResult)
async def advancement_restore_all(
    user_id: UserId,
    is_admin: IsAdmin = False,
    session=Depends(get_session(), scope='function'),
) -> AdvancementRestoreResult:
    return await BeyonderService(session, user_id, is_admin=is_admin).restore_all_advancements()


@beyonder_router.post(
    '/history/{purpose_user_id}',
    response_model=AdvancementEntry,
)
async def advancement_create(
    user_id: UserId,
    query: CreateAdvancement,
    purpose_user_id: int = Path(gt=0, le=2_147_483_647),
    is_admin: IsAdmin = False,
    session=Depends(get_session(), scope='function'),
) -> AdvancementEntry:
    return await BeyonderService(session, user_id, purpose_user_id, is_admin).create_advancement(query)
