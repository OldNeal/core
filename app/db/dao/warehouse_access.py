from app.db.dao.base import BaseDAO
from app.db.models.organ import WarehouseAccessDB


class WarehouseAccessDAO(BaseDAO[WarehouseAccessDB]):
    model = WarehouseAccessDB
