from app.exception.base import BaseException


class GameAccountNotFoundError(BaseException):
    status_code = 404
    default_message = 'Игровой аккаунт не найден'


class GameSessionNotFoundError(BaseException):
    status_code = 404
    default_message = 'Партия не найдена'


class GameSessionConflictError(BaseException):
    status_code = 409
    default_message = 'В этой теме уже есть активная партия'


class GameVersionConflictError(BaseException):
    status_code = 409
    default_message = 'Партия уже изменилась или завершилась'
