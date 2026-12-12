from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.depends.session import get_session
from app.api.depends.user import UserId
from app.exception import get_exception_codes
from app.exception.achievement import AchievementNotEarned, AchievementNotFound, MetricsHistoryAlreadyRestored
from app.exception.base import UserDontFind
from app.service.achievement import AchievementService
from app.validate.api.achievement import (
    AchievementBalance,
    AchievementCatalogEntry,
    AchievementProgress,
    AchievementSeriesPage,
    AchievementShowcase,
    AchievementStatistics,
    AnswerMetricsRestore,
)
from app.validate.api.exception import BaseExceptionResponse


achievement_router = APIRouter(prefix='/achievements', tags=['achievements'])
ReadSession = Annotated[AsyncSession, Depends(get_session(commit=False))]
WriteSession = Annotated[AsyncSession, Depends(get_session(), scope='function')]
USER_ERRORS = get_exception_codes(codes=[UserDontFind.status_code])


@achievement_router.post(
    '/metrics/restore',
    response_model=AnswerMetricsRestore,
    responses=USER_ERRORS | {
        400: {'description': 'Некорректный заголовок запроса', 'model': BaseExceptionResponse},
        MetricsHistoryAlreadyRestored.status_code: {
            'description': MetricsHistoryAlreadyRestored.default_message,
            'model': MetricsHistoryAlreadyRestored.model_response,
        },
    },
)
async def achievement_metrics_restore(user_id: UserId, session: WriteSession) -> AnswerMetricsRestore:
    return await AchievementService(session).restore_metrics(user_id)


@achievement_router.get('/catalog', response_model=list[AchievementCatalogEntry])
async def achievement_catalog(session: ReadSession) -> list[AchievementCatalogEntry]:
    return await AchievementService(session).catalog()


@achievement_router.get('/collection', response_model=list[AchievementProgress], responses=USER_ERRORS)
async def achievement_collection(user_id: UserId, session: WriteSession) -> list[AchievementProgress]:
    return await AchievementService(session).collection(user_id)


@achievement_router.get('/collection/pages', response_model=AchievementSeriesPage, responses=USER_ERRORS)
async def achievement_collection_pages(user_id: UserId, session: WriteSession, page: int = Query(0, ge=0),
                                       per_page: int = Query(5, ge=1, le=100), show_all: bool = False,
                                       sort_progress: bool = False) -> AchievementSeriesPage:
    return await AchievementService(session).collection_page(user_id, page, per_page, show_all, sort_progress)


@achievement_router.get('/balance', response_model=AchievementBalance, responses=USER_ERRORS)
async def achievement_balance(user_id: UserId, session: ReadSession) -> AchievementBalance:
    return await AchievementService(session).balance(user_id)


@achievement_router.get('/stats', response_model=AchievementStatistics, responses=USER_ERRORS)
async def achievement_statistics(user_id: UserId, session: ReadSession) -> AchievementStatistics:
    return await AchievementService(session).statistics(user_id)


@achievement_router.put(
    '/showcase',
    response_model=AchievementShowcase,
    responses=USER_ERRORS | {
        AchievementNotEarned.status_code: {
            'description': AchievementNotEarned.default_message,
            'model': AchievementNotEarned.model_response,
        },
    },
)
async def achievement_showcase(
    user_id: UserId, query: AchievementShowcase, session: WriteSession,
) -> AchievementShowcase:
    return await AchievementService(session).set_showcase(user_id, query)


@achievement_router.get(
    '/{code}',
    response_model=list[AchievementProgress],
    responses=USER_ERRORS | {
        AchievementNotFound.status_code: {
            'description': AchievementNotFound.default_message,
            'model': AchievementNotFound.model_response,
        },
    },
)
async def achievement_info(code: str, user_id: UserId, session: WriteSession) -> list[AchievementProgress]:
    return await AchievementService(session).achievement(user_id, code)
