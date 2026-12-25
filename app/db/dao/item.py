from app.db.dao.base import BaseDAO
from app.db.models.item import InventoryDB, ItemDB, ItemSketchDB
from sqlalchemy import select, func
from sqlalchemy.orm import joinedload
from app.db.dao.item_sketch import ItemSketchDAO


class ItemDAO(BaseDAO[ItemDB]):
    model = ItemDB
    load = [joinedload(model.sketch)]

    async def query_stacks(self, inventory_id: int, sketch_id: int):
        query = (
            select(self.model)
            .where(self.model.inventory_id == inventory_id, self.model.sketch_id == sketch_id)
            .order_by(self.model.id)
            .options(*self.load)
            .execution_options(populate_existing=True)
        )
        return list(await self.session.scalars(query))

    async def query_by_user_id_and_tag(self, user_id: int, tag: str):
        query = (
            select(self.model)
            .join(InventoryDB, self.model.inventory_id == InventoryDB.id)
            .join(ItemSketchDB, self.model.sketch_id == ItemSketchDB.id)
            .where(InventoryDB.user_id == user_id, ItemSketchDB.tag == tag)
        )
        if self.load:
            query = query.options(*self.load)
        result = await self.session.execute(query)
        return result.unique().scalar_one_or_none()

    async def query_inventory_paginated(
        self,
        inventory_id: int,
        page: int | None = None,
        per_page: int = 5,
        search: str | None = None,
    ):
        totals = (
            select(
                self.model.sketch_id,
                func.sum(self.model.quantity).label('quantity'),
                func.min(self.model.id).label('first_stack_id'),
            )
            .where(self.model.inventory_id == inventory_id)
            .group_by(self.model.sketch_id)
            .subquery()
        )
        query = (
            select(ItemSketchDB, totals.c.quantity)
            .join(totals, totals.c.sketch_id == ItemSketchDB.id)
            .order_by(totals.c.first_stack_id)
        )
        if search:
            query = query.where(ItemSketchDAO.search_filter(search))
        count = await self.session.scalar(select(func.count()).select_from(query.order_by(None).subquery()))
        if page is not None:
            query = query.offset(page * per_page).limit(per_page)
        return (await self.session.execute(query)).all(), count
