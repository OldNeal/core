from app.db.dao.base import BaseDAO
from app.db.models.item import InventoryDB


class InventoryDAO(BaseDAO[InventoryDB]):
    model = InventoryDB

    async def query_by_user_id(self, user_id: int):
        return await self.find_one_or_none({'user_id': user_id})

    async def query_by_warehouse_id(self, warehouse_id: int):
        return await self.find_one_or_none({'warehouse_id': warehouse_id})
