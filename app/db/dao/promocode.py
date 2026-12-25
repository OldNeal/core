from sqlalchemy import DateTime, func, select
from sqlalchemy.orm import lazyload, selectinload

from app.db.dao.base import BaseDAO
from app.db.models.item import ItemDB
from app.db.models.main import UserDB
from app.db.models.promocode import PromoCodeDB, PromoCodeRedemptionDB


class PromoCodeDAO(BaseDAO[PromoCodeDB]):
    model = PromoCodeDB
    load = [
        selectinload(PromoCodeDB.items),
        selectinload(PromoCodeDB.buffs),
        selectinload(PromoCodeDB.redemptions).lazyload(PromoCodeRedemptionDB.promo_code),
    ]

    async def exists_by_code(self, code: str) -> bool:
        statement = select(select(self.model.id).where(self.model.code == code).exists())
        return bool(await self.session.scalar(statement))

    async def query_for_update(self, **filters):
        return await self.session.scalar(
            select(self.model).filter_by(**filters).options(*self.load)
            .with_for_update().execution_options(populate_existing=True)
        )

    async def query_owned_paginated(self, user_id, page=None, per_page=5):
        statement = (
            select(self.model).where(self.model.owner_id == user_id)
            .order_by(self.model.id.desc()).options(*self.load)
        )
        return await self.paginate(statement, page, per_page)

    async def lock_user(self, user_id):
        return await self.session.scalar(
            select(UserDB).options(lazyload('*')).where(UserDB.id == user_id)
            .with_for_update().execution_options(populate_existing=True)
        )

    async def query_inventory_item_for_update(self, inventory_id, item_id):
        return await self.session.scalar(
            select(ItemDB).options(lazyload('*'))
            .where(ItemDB.sketch_id == item_id, ItemDB.inventory_id == inventory_id)
            .with_for_update().execution_options(populate_existing=True)
        )

    async def query_reward_stack_for_update(self, inventory_id, sketch_id, data):
        candidates = await self.query_reward_stacks_for_update(inventory_id, sketch_id, data)
        return next(iter(candidates), None)

    async def query_reward_stacks_for_update(self, inventory_id, sketch_id, data):
        candidates = (await self.session.scalars(
            select(ItemDB).options(lazyload('*'))
            .where(ItemDB.inventory_id == inventory_id, ItemDB.sketch_id == sketch_id)
            .order_by(ItemDB.id).with_for_update()
            .execution_options(populate_existing=True)
        )).all()
        return [item for item in candidates if item.data == data]

    async def current_time(self):
        value = await self.session.scalar(select(func.clock_timestamp(type_=DateTime(timezone=True))))
        return value.replace(tzinfo=None)
