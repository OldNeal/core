from app.exception.base import BaseException


class ItemDontFindException(BaseException):
    default_message = 'Предмет не найден'
    status_code = 437


class ItemQuantityException(BaseException):
    default_message = 'Недостаточно предметов: запрошено {quantity}, доступно {available}'
    status_code = 438


class ItemSelfTransferException(BaseException):
    default_message = 'Нельзя передать предмет самому себе'
    status_code = 481


class ItemUseUnavailableException(BaseException):
    default_message = 'Предмет нельзя использовать'
    status_code = 400


class ItemTransferUnavailableException(BaseException):
    default_message = 'Этот предмет нельзя передавать'
    status_code = 403
