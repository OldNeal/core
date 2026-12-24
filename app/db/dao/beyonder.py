from app.db.dao.base import BaseDAO
from app.db.models.beyonder import BeyonderDB, MadnessClockDB, PathDB, SequenceDB
from app.db.models.main import UserDB
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import select, or_
from sqlalchemy.orm import Load, joinedload


class BeyonderDAO(BaseDAO[BeyonderDB]):
    model = BeyonderDB
    load = [joinedload(model.user)]

    async def madness_clock(self) -> MadnessClockDB | None:
        return await self.session.get(MadnessClockDB, 1)

    async def madness_players(self):
        query = (
            select(UserDB)
            .options(
                Load(UserDB).lazyload('*'),
                joinedload(UserDB.tg_user),
                joinedload(UserDB.ds_user),
                joinedload(UserDB.beyonder).joinedload(BeyonderDB.seq)
                .joinedload(SequenceDB.path).options(joinedload(PathDB.god), joinedload(PathDB.ga)),
            )
            .where(or_(UserDB.madness_points > 0, UserDB.beyonder.has()))
            .order_by(UserDB.id)
            .with_for_update(of=UserDB)
        )
        return await self.session.scalars(query)

    async def zero_occupied(self, path_id: int) -> bool:
        query = select(self.model.id).join(SequenceDB).where(
            SequenceDB.path_id == path_id, SequenceDB.number == 0, self.model.ga_id.is_(None),
        )
        return bool(await self.session.scalar(select(query.exists())))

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
