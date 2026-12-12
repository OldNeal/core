from datetime import datetime

from app.validate.api.item import ItemInfo
from app.validate.logic.shop import Code, Quantity, ShopModel


class ShopBuy(ShopModel):
    price: Code
    quantity: Quantity = 1


class ShopAvailability(ShopModel):
    blocked_by: list[str]
    remaining: dict[str, int]
    resets_at: dict[str, datetime]


class ShopOffer(ShopModel):
    code: Code
    item: ItemInfo
    prices: dict[Code, list[ItemInfo]]
    availability: ShopAvailability


class ShopOfferPage(ShopModel):
    offers: list[ShopOffer]
    count: int
    page: int
    pages: int


class ShopPurchase(ShopModel):
    code: Code
    item: ItemInfo
    paid: list[ItemInfo]
