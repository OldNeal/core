from app.db.dao.base import BaseDAO
from app.db.models.main import DsServerDB
from sqlalchemy import select, func
from sqlalchemy.dialects.postgresql import insert


class DsServerDAO(BaseDAO[DsServerDB]):
    model = DsServerDB

    async def list_discord_ids(self):
        return (await self.session.execute(select(self.model.id, self.model.ds_id))).all()

    async def upsert(self, ds_id: int, name: str) -> DsServerDB:
        statement = insert(self.model).values(ds_id=ds_id, name=name).on_conflict_do_update(
            index_elements=['ds_id'],
            set_={'name': name, 'updated_at': func.now()},
        ).returning(self.model)
        return (await self.session.execute(statement, execution_options={'populate_existing': True})).scalar_one()
