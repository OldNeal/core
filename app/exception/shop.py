from app.exception.base import BaseException


class ShopOfferNotFound(BaseException):
    status_code = 404
    default_message = 'Товар не найден'


class ShopPurchaseRejected(BaseException):
    status_code = 409
    default_message = 'Покупка отклонена: {reason}'


class ShopUnavailable(BaseException):
    status_code = 503
    default_message = 'Магазин временно недоступен'
