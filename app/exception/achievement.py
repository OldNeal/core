from app.exception.base import BaseException


class MetricsHistoryAlreadyRestored(BaseException):
    status_code = 409
    default_message = 'История метрик уже восстановлена'
