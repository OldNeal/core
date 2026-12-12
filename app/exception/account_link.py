from app.exception.base import BaseException


class AccountLinkPlatformMissingError(BaseException):
    default_message = 'У аккаунта нет привязки к этой платформе.'
    status_code = 440


class AccountLinkRecipientNotFoundError(BaseException):
    default_message = 'Аккаунт OldNeal получателя не найден.'
    status_code = 441


class AccountLinkRateLimitExceededError(BaseException):
    default_message = 'Слишком много заявок. Повторите запрос через минуту.'
    status_code = 442


class AccountLinkAlreadyPendingError(BaseException):
    default_message = 'У одного из участников уже есть активная заявка.'
    status_code = 443


class AccountLinkAlreadyLinkedError(BaseException):
    default_message = 'У аккаунта уже есть привязка к другой платформе.'
    status_code = 444


class AccountLinkAccountBannedError(BaseException):
    default_message = 'Привязка для заблокированного аккаунта недоступна.'
    status_code = 445


class AccountLinkCodesBlockedError(BaseException):
    default_message = 'Получатель запретил коды привязки в настройках аккаунта.'
    status_code = 446


class AccountLinkNotFoundError(BaseException):
    default_message = 'Заявка не найдена или срок её действия истёк.'
    status_code = 447


class AccountLinkClosedError(BaseException):
    default_message = 'Заявка уже закрыта.'
    status_code = 448


class AccountLinkExpiredError(BaseException):
    default_message = 'Срок действия заявки истёк.'
    status_code = 449


class AccountLinkBusyError(BaseException):
    default_message = 'Заявка уже обрабатывается. Повторите запрос.'
    status_code = 450


class AccountLinkUnexpectedCodeError(BaseException):
    default_message = 'Код вводится на стороне инициатора.'
    status_code = 451


class AccountLinkNotReadyError(BaseException):
    default_message = 'Заявка пока недоступна для подтверждения.'
    status_code = 452


class AccountLinkRecipientChangedError(BaseException):
    default_message = 'Привязка получателя изменилась.'
    status_code = 489


class AccountLinkCodeRequiredError(BaseException):
    default_message = 'Для завершения привязки введите код.'
    status_code = 490


class AccountLinkConfirmationRequiredError(BaseException):
    default_message = 'Сначала получатель должен подтвердить заявку.'
    status_code = 491


class AccountLinkInvalidCodeError(BaseException):
    default_message = 'Код привязки неверен.'
    status_code = 492


class AccountLinkDiscordOwnerChangedError(BaseException):
    default_message = 'Владелец Discord изменился.'
    status_code = 493


class AccountLinkInitiatorNotFoundError(BaseException):
    default_message = 'Аккаунт инициатора больше недоступен.'
    status_code = 494


class AccountLinkAccountNotFoundError(BaseException):
    default_message = 'Один из аккаунтов больше недоступен.'
    status_code = 495


class AccountLinkAccountsChangedError(BaseException):
    default_message = 'Привязки аккаунтов изменились.'
    status_code = 496


class AccountLinkRecipientRequiredError(BaseException):
    default_message = 'Укажите ID получателя на другой платформе.'
    status_code = 497


class AccountLinkWrongPlatformError(BaseException):
    default_message = 'Подтвердите заявку с указанной платформы.'
    status_code = 498


class AccountLinkAchievementDataError(BaseException):
    default_message = 'На удаляемом аккаунте есть достижения или кошелёк. Перенос этих данных пока недоступен.'
    status_code = 499
