from app.db.dao.base import BaseDAO
from app.db.models.main import DsUserDB, TgUserDB, UserDB
from app.db.models.beyonder import BeyonderDB, PathDB, SequenceDB
from app.db.models.organ import MemberDB
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import select, update, func, or_
from sqlalchemy.orm import joinedload, selectinload


class UserDAO(BaseDAO[UserDB]):
    model = UserDB

    async def unrestored_advancement_ids(self):
        statement = select(self.model.id).where(self.model.advancement_restored.is_(False)).order_by(self.model.id)
        return list(await self.session.scalars(statement))

    async def claim_advancement_restore(self, user_id: int) -> bool:
        statement = (
            update(UserDB)
            .where(UserDB.id == user_id, UserDB.advancement_restored.is_(False))
            .values(advancement_restored=True)
            .returning(UserDB.id)
        )
        return await self.session.scalar(statement) is not None

    load_beyonder_path = joinedload(model.beyonder).joinedload(BeyonderDB.seq).joinedload(SequenceDB.path).joinedload(PathDB.god)
    load = [
        load_beyonder_path,
        joinedload(model.achievement_metrics),
        selectinload(model.achievements),
        joinedload(model.achievement_wallet),
    ]

    def _search_users_query(
        self,
        user_id: int | None = None,
        tg_id: int | None = None,
        username: str | None = None,
        name: str | None = None,
        *,
        ds_id: int | None = None,
    ):
        filters = []
        if user_id is not None:
            filters.append(self.model.id == user_id)
        elif tg_id is not None:
            filters.append(self.model.tg_id == tg_id)
        elif ds_id is not None:
            filters.append(DsUserDB.ds_id == ds_id)
        elif username and (search_username := username.strip().lstrip('@').strip().lower()):
            filters.extend((
                func.lower(TgUserDB.username).contains(search_username, autoescape=True),
                func.lower(DsUserDB.username).contains(search_username, autoescape=True),
            ))
        elif name and name.strip():
            filters.append(
                func.lower(func.coalesce(self.model._name, TgUserDB.fullname)).contains(
                    name.strip().lower(),
                    autoescape=True,
                )
            )
            filters.append(
                func.lower(func.coalesce(func.nullif(DsUserDB.global_name, ''), DsUserDB.username))
                .contains(name.strip().lower(), autoescape=True)
            )

        query = (
            select(self.model)
            .outerjoin(TgUserDB, TgUserDB.tg_id == self.model.tg_id)
            .outerjoin(DsUserDB, DsUserDB.user_id == self.model.id)
            .order_by(
                func.lower(
                    func.coalesce(TgUserDB.fullname, TgUserDB.username, self.model._name, '')
                ),
                self.model.id,
            )
        )
        if filters:
            query = query.where(or_(*filters))
        if self.load:
            query = query.options(*self.load)
        return query

    async def search_users_paginated(
        self,
        user_id: int | None = None,
        tg_id: int | None = None,
        username: str | None = None,
        name: str | None = None,
        page: int | None = None,
        per_page: int = 5,
        *,
        ds_id: int | None = None,
        without_organ: bool = False,
    ):
        query = self._search_users_query(user_id, tg_id, username, name, ds_id=ds_id)
        if without_organ:
            query = query.where(~self.model.member.has())
        return await self.paginate(query, page, per_page)

    async def query_by_user_id(self, user_id: int, *, populate_existing: bool = False):
        return await self.find_one_or_none({'id': user_id}, populate_existing=populate_existing)

    async def lock_organ_membership(self, user_id: int) -> bool:
        # The user row exists even before the first membership.
        statement = (
            select(self.model.id)
            .where(self.model.id == user_id)
            .with_for_update(key_share=True)
        )
        return await self.session.scalar(statement) is not None

    async def lock_inventories(self, *user_ids: int) -> bool:
        ids = set(user_ids)
        # Lock owners in order, including users whose inventories do not exist yet.
        with self.session.no_autoflush:
            locked = await self.session.scalars(
                select(self.model.id)
                .where(self.model.id.in_(ids))
                .order_by(self.model.id)
                .with_for_update(key_share=True)
            )
        return set(locked) == ids

    async def query_by_tg_id(self, tg_id: int):
        return await self.find_one_or_none({'tg_id':tg_id})

    async def search_users(
        self,
        user_id: int | None = None,
        tg_id: int | None = None,
        username: str | None = None,
        name: str | None = None,
        page: int | None = None,
        per_page: int = 5,
        *,
        ds_id: int | None = None,
    ):
        query = self._search_users_query(user_id, tg_id, username, name, ds_id=ds_id)
        if page is not None:
            query = query.offset(page * per_page).limit(per_page)
        result = await self.session.execute(query)
        return result.unique().scalars().all()

    async def get_all_users(
        self,
        page: int | None = None,
        per_page: int = 5,
        ):
        return await self.search_users(page=page, per_page=per_page)

    async def get_organ_owner_by_organ_id(self, organ_id: int):
        try:
            query = select(self.model).join(MemberDB).filter_by(organ_id=organ_id, rank=0)
            if self.load and len(self.load) > 0:
                query = query.options(*self.load)
            result = await self.session.execute(query)
            record = result.scalar_one_or_none()
            return record
        except SQLAlchemyError as e:
            raise

    async def get_members_by_organ_id(self, organ_id: int):
        try:
            query = select(self.model).join(MemberDB).filter_by(organ_id=organ_id)
            if self.load and len(self.load) > 0:
                query = query.options(*self.load)
            result = await self.session.execute(query)
            record = result.scalars().all()
            return record
        except SQLAlchemyError as e:
            raise

    async def get_members_by_organ_id_paginated(
        self,
        organ_id: int,
        page: int | None = None,
        per_page: int = 5,
    ):
        query = (
            select(self.model)
            .join(MemberDB)
            .where(MemberDB.organ_id == organ_id)
            .order_by(MemberDB.rank, self.model.id)
        )
        if self.load:
            query = query.options(*self.load)
        return await self.paginate(query, page, per_page)

    async def get_beyonders_by_path_id(self, path_id: int):
        try:
            query = select(self.model).join(BeyonderDB).join(SequenceDB).filter_by(path_id=path_id)
            if self.load and len(self.load) > 0:
                query = query.options(*self.load)
            result = await self.session.execute(query)
            record = result.scalars().all()
            return record
        except SQLAlchemyError as e:
            raise

    async def get_beyonders_by_path_id_paginated(
        self,
        path_id: int,
        page: int | None = None,
        per_page: int = 5,
    ):
        query = (
            select(self.model)
            .join(BeyonderDB)
            .join(SequenceDB)
            .where(SequenceDB.path_id == path_id, BeyonderDB.ga_id.is_(None))
            .order_by(SequenceDB.number, self.model.id)
        )
        if self.load:
            query = query.options(*self.load)
        return await self.paginate(query, page, per_page)

    async def get_ga_by_path_id(self, path_id: int):
        try:
            subquery = select(PathDB.ga_id).filter_by(id=path_id).scalar_subquery()
            query = select(self.model).join(BeyonderDB).filter_by(ga_id=subquery)
            if self.load and len(self.load) > 0:
                query = query.options(*self.load)
            result = await self.session.execute(query)
            record = result.scalar_one_or_none()
            return record
        except SQLAlchemyError as e:
            raise

    async def get_beyonders_by_sequence_paginated(self, sequence: int, page: int, per_page: int):
        query = (
            select(self.model)
            .join(BeyonderDB)
            .options(self.load_beyonder_path, joinedload(self.model.beyonder).joinedload(BeyonderDB.ga))
            .order_by(self.model.id)
        )
        if sequence == -1:
            query = query.where(BeyonderDB.ga_id.is_not(None))
        else:
            query = query.join(SequenceDB).where(BeyonderDB.ga_id.is_(None), SequenceDB.number == sequence)
        return await self.paginate(query, page, per_page)
