from app.db.dao.base import BaseDAO
from app.db.models.beyonder import BeyonderDB, SequenceDB
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import select
from sqlalchemy.orm import joinedload


class BeyonderDAO(BaseDAO[BeyonderDB]):
    model = BeyonderDB
    load = [joinedload(model.user)]

    async def query_by_user_id(self, user_id: int):
        return await self.find_one_or_none({'user_id':user_id})

    async def query_many_by_path_id(self, path_id: int):
        try:
            query = select(self.model).join(SequenceDB).filter_by(path_id=path_id)
            if self.load and len(self.load) > 0:
                query = query.options(*self.load)
            result = await self.session.execute(query)
            record = result.scalars().all()
            return record
        except SQLAlchemyError as e:
            raise

    async def query_by_path_id(self, path_id: int, seq: int):
        try:
            query = select(self.model).join(SequenceDB).filter_by(path_id=path_id, number=seq)
            if self.load and len(self.load) > 0:
                query = query.options(*self.load)
            result = await self.session.execute(query)
            record = result.scalars().all()
            return record
        except SQLAlchemyError as e:
            raise

    async def query_ga_by_ga_id(self, ga_id: int):
        try:
            query = select(self.model).filter_by(ga_id=ga_id)
            if self.load and len(self.load) > 0:
                query = query.options(*self.load)
            result = await self.session.execute(query)
            record = result.scalar_one_or_none()
            return record
        except SQLAlchemyError as e:
            raise

    async def query_by_seq(self, seq: int):
        try:
            query = select(self.model).join(SequenceDB).filter_by(number=seq)
            if self.load and len(self.load) > 0:
                query = query.options(*self.load)
            result = await self.session.execute(query)
            record = result.scalars().all()
            return record
        except SQLAlchemyError as e:
            raise
