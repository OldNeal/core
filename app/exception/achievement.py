from app.exception.base import BaseException


class MetricsHistoryAlreadyRestored(BaseException):
    status_code = 409
    default_message = 'История метрик уже восстановлена'


class AchievementNotEarned(BaseException):
    status_code = 409
    default_message = 'В витрину можно добавить только полученные достижения'


class AchievementNotFound(BaseException):
    status_code = 404
    default_message = 'Достижение не найдено'
