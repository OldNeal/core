from app.exception.base import BaseException


class SampleNotFoundError(BaseException):
    status_code = 404
    default_message = 'Запись не найдена'
