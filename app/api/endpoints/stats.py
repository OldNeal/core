from fastapi import APIRouter, Depends, Path, Query
from app.api.depends.session import get_session
from app.api.depends.user import OptionalUserId
from app.exception.base import PageDontFindError
from app.service.stats import StatsService
from app.validate.api.exception import BaseExceptionResponse
from app.validate.api.stats import AnswerAllStats, AnswerGlobalMetrics, AnswerLeaderboard, LeaderboardKind, AnswerSequenceBeyonders

stats_router = APIRouter(prefix='/stats', tags=['stats'])


@stats_router.get('/metrics', response_model=AnswerGlobalMetrics)
async def stats_metrics(session=Depends(get_session(commit=False))) -> AnswerGlobalMetrics:
    return await StatsService(session).global_metrics()

@stats_router.get('/all', response_model=AnswerAllStats)
async def stats_all(              
                     session = Depends(get_session())
                     ):
    return await StatsService(session).all()


@stats_router.get(
    '/leaderboards/{kind}',
    response_model=AnswerLeaderboard,
    responses={400: {'description': 'Ошибка валидации запроса', 'model': BaseExceptionResponse}},
)
async def stats_leaderboard(
    kind: LeaderboardKind,
    user_id: OptionalUserId = None,
    session=Depends(get_session(commit=False)),
):
    return await StatsService(session, user_id=user_id).leaderboard(kind)


@stats_router.get(
    '/beyonders/{sequence}', response_model=AnswerSequenceBeyonders,
    responses={400: {'description': 'Ошибка валидации запроса', 'model': BaseExceptionResponse},
               475: {'description': PageDontFindError.default_message, 'model': PageDontFindError.model_response}},
)
async def stats_sequence_beyonders(
    sequence: int = Path(ge=-1, le=9),
    page: int = Query(0, ge=0),
    per_page: int = Query(5, ge=1, le=50),
    session=Depends(get_session(commit=False)),
):
    return await StatsService(session).sequence_beyonders(sequence, page, per_page)
