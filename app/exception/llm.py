from app.exception.base import BaseException


class LLMException(BaseException):
    default_message = 'Ошибка обращения к языковой модели'
    status_code = 502


class LLMConfigurationException(LLMException):
    default_message = 'Некорректная конфигурация провайдера языковой модели'
    status_code = 425


class LLMRequestException(LLMException):
    status_code = 423
    default_message = 'Не удалось выполнить запрос к языковой модели'


class LLMResponseException(LLMException):
    status_code = 424
    default_message = 'Некорректный ответ языковой модели'


class LLMDailyLimitException(LLMException):
    default_message = 'Дневной лимит ответов ИИ исчерпан. Он обновится в 00:00 по московскому времени.'
    status_code = 421
