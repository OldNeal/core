from functools import partial

from app.logging.base import botlog
from app.logic.shop import ShopLogic
from app.service.base import BaseService
from app.validate.api.shop import ShopOfferPage


class ShopService(BaseService):
    def __init__(self, session, user_id: int):
        super().__init__(session, user_id)
        self.logic = ShopLogic(session, user_id)

    async def list_offers(self):
        return await self.logic.list_offers()

    async def offers_page(self, page: int, per_page: int) -> ShopOfferPage:
        return await self.logic.offers_page(page, per_page)

    async def get_offer(self, code):
        return await self.logic.get_offer(code)

    async def buy(self, code, query):
        result = await self.logic.buy(code, query)
        self.session.info.setdefault('after_commit', []).append(
            partial(
                botlog.shop_buy, user_id=self.user_id, offer=code,
                item_id=result.item.item_id, quantity=query.quantity, price=query.price,
                paid={item.tag: item.quantity for item in result.paid},
            ),
        )
        return result
