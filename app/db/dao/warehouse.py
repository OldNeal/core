from app.db.dao.base import BaseDAO
from app.db.models.organ import WarehouseAccessDB, WarehouseDB
from app.db.models.item import InventoryDB, ItemDB
from sqlalchemy import select, and_


class WarehouseDAO(BaseDAO[WarehouseDB]):
    model = WarehouseDB

    async def reward_warehouse(self, organ_id: int, warehouse_id: int | None) -> WarehouseDB | None:
        if warehouse_id is not None:
            return await self.find_one_or_none({'organ_id': organ_id, 'id': warehouse_id})
        query = select(WarehouseDB).where(WarehouseDB.organ_id == organ_id).order_by(WarehouseDB.id).limit(1)
        return await self.session.scalar(query)

    async def list_for_member(self, organ_id: int, member_id: int):
        query = (
            select(WarehouseDB, WarehouseAccessDB)
            .outerjoin(WarehouseAccessDB, and_(
                WarehouseAccessDB.warehouse_id == WarehouseDB.id,
                WarehouseAccessDB.member_id == member_id,
            ))
            .where(WarehouseDB.organ_id == organ_id)
            .order_by(WarehouseDB.id)
        )
        return (await self.session.execute(query)).all()

    async def has_items(self, *, organ_id: int, warehouse_id: int | None = None) -> bool:
        query = (
            select(ItemDB.id)
            .join(InventoryDB, InventoryDB.id == ItemDB.inventory_id)
            .join(WarehouseDB, WarehouseDB.id == InventoryDB.warehouse_id)
            .where(WarehouseDB.organ_id == organ_id)
        )
        if warehouse_id is not None:
            query = query.where(WarehouseDB.id == warehouse_id)
        return await self.session.scalar(select(query.exists()))
