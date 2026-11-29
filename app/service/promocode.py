from app.logic.promocode import PromoCodeLogic
from app.service.base import BaseService
from app.validate.api.promocode import QueryPromoCodeCreate, QueryPromoCodeSettings


class PromoCodeService(BaseService):
    def __init__(
        self,
        session,
        user_id: int | None = None,
        purpose_user_id: int | None = None,
        is_admin: bool = False,
    ):
        super().__init__(session, user_id, purpose_user_id, is_admin)
        self.logic = PromoCodeLogic(
            session, user_id=user_id, purpose_user_id=purpose_user_id, is_admin=self.is_admin,
        )

    async def info(self, promo_id: int):
        return await self.logic.info(promo_id)

    async def exists(self, code: str):
        return await self.logic.exists(code)

    async def create(self, query: QueryPromoCodeCreate):
        return await self.logic.create(query)

    async def list_owned(self, page: int | None = None, per_page: int = 5):
        return await self.logic.list_owned(page, per_page)

    async def settings_redact(self, promo_id: int, query: QueryPromoCodeSettings):
        return await self.logic.settings_redact(promo_id, query)

    async def activate(self, code: str):
        return await self.logic.activate(code)
