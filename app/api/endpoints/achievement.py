from fastapi import APIRouter, Depends

from app.api.depends.session import get_session
from app.api.depends.user import UserId
from app.exception import get_exception_codes
from app.exception.achievement import MetricsHistoryAlreadyRestored
from app.service.achievement import AchievementService
from app.validate.api.achievement import AnswerMetricsRestore
from app.validate.api.exception import BaseExceptionResponse


achievement_router = APIRouter(prefix='/achievements', tags=['achievements'])


@achievement_router.post(
    '/metrics/restore',
    response_model=AnswerMetricsRestore,
    responses=get_exception_codes(codes=[432]) | {
        400: {'description': 'Некорректный заголовок запроса', 'model': BaseExceptionResponse},
        409: {
            'description': MetricsHistoryAlreadyRestored.default_message,
            'model': MetricsHistoryAlreadyRestored.model_response,
        },
    },
    summary='Восстановить историю метрик текущего пользователя',
)
async def achievement_metrics_restore(user_id: UserId, session=Depends(get_session(), scope='function')):
    return await AchievementService(session).restore_metrics(user_id)
