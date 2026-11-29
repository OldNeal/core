from app.exception.base import BaseException


class PromoCodeDontFindException(BaseException):
    default_message = 'Промокод не найден'
    status_code = 482


class PromoCodeAlreadyExistsException(BaseException):
    default_message = 'Промокод уже существует'
    status_code = 483


class PromoCodeFundingException(BaseException):
    default_message = 'Запас наград недостаточен'
    status_code = 484


class PromoCodeTotalLimitException(BaseException):
    default_message = 'Общий лимит активаций исчерпан'
    status_code = 485


class PromoCodeUserLimitException(BaseException):
    default_message = 'Лимит активаций пользователя исчерпан'
    status_code = 486


class PromoCodeCooldownException(BaseException):
    default_message = 'Интервал между активациями ещё не прошёл'
    status_code = 487


class PromoCodeSettingsException(BaseException):
    default_message = 'Некорректные настройки промокода'
    status_code = 488
