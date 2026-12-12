from app.db.dao.base import BaseDAO
from app.db.models.main import DsUserDB
from sqlalchemy import select, func
from sqlalchemy.dialects.postgresql import insert


class DsUserDAO(BaseDAO[DsUserDB]):
    model = DsUserDB

    async def lock_by_ds_id(self, ds_id: int) -> DsUserDB | None:
        return await self.session.scalar(
            select(self.model).where(self.model.ds_id == ds_id).with_for_update(),
        )

    async def upsert(self, ds_id: int, username: str, global_name: str | None) -> DsUserDB:
        values = {'username': username, 'global_name': global_name}
        statement = insert(self.model).values(ds_id=ds_id, **values).on_conflict_do_update(
            index_elements=['ds_id'],
            set_=values | {'updated_at': func.now()},
        ).returning(self.model)
        return (await self.session.execute(statement, execution_options={'populate_existing': True})).scalar_one()
