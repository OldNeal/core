from app.db.dao.base import BaseDAO, AsyncSession
from app.db.dao.achievement import UserMetricsDAO
from app.db.dao.promocode import PromoCodeDAO
from app.db.models.main import ChatDB, DsServerDB, DsUserDB, TgChatDB, TgUserDB, UserDB
from app.db.models.beyonder import AdvancementDB, BeyonderDB, PathDB, SequenceDB, GreatAncientDB
from app.db.models.organ import MemberDB, OrganDB, OrganEventDB, WarehouseAccessDB, WarehouseDB
from app.db.models.newspaper import NewsPaperDB, ReaderDB, EDITOR_RANK
from app.db.models.player import PlayerDB
from app.db.models.question import EruditeDB, QuestionDB, AnswerQuestionDB, ResultsQuestionDB
from app.db.models.item import InventoryDB, ItemDB, ItemSketchDB
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import select, update, delete, func, join, or_, all_, and_, any_, case, cast, String
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import selectinload, joinedload
from app.db.base import Base
from datetime import UTC, datetime, date

class UserDAO(BaseDAO[UserDB]):
    model = UserDB

    async def claim_advancement_restore(self, user_id: int) -> bool:
        statement = (
            update(UserDB)
            .where(UserDB.id == user_id, UserDB.advancement_restored.is_(False))
            .values(advancement_restored=True)
            .returning(UserDB.id)
        )
        return await self.session.scalar(statement) is not None
    load = [joinedload(model.beyonder).joinedload(BeyonderDB.seq).joinedload(SequenceDB.path).joinedload(PathDB.god)]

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
    ):
        return await self.paginate(
            self._search_users_query(user_id, tg_id, username, name, ds_id=ds_id),
            page,
            per_page,
        )

    async def query_by_user_id(self, user_id: int):
        return await self.find_one_or_none({'id':user_id})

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

class ChatDAO(BaseDAO[ChatDB]):
    model = ChatDB

    async def list_telegram_ids(self):
        statement = select(self.model.id, self.model.tg_id).where(self.model.tg_id.is_not(None))
        return (await self.session.execute(statement)).tuples().all()

    async def query_by_tg_id(self, tg_id: int, *, lock: bool = False) -> ChatDB | None:
        statement = select(self.model).where(self.model.tg_id == tg_id)
        if lock:
            statement = statement.with_for_update(of=self.model)
        return await self.session.scalar(statement)

    async def get_or_create_by_tg_id(self, tg_id: int) -> tuple[ChatDB, bool]:
        statement = (
            insert(self.model).values(tg_id=tg_id)
            .on_conflict_do_nothing(index_elements=['tg_id'])
            .returning(self.model.id)
        )
        chat = await self.query_by_tg_id(tg_id, lock=True)
        if chat is not None:
            return chat, False
        while True:
            inserted_id = await self.session.scalar(statement)
            chat = await self.query_by_tg_id(tg_id, lock=True)
            if chat is not None:
                return chat, inserted_id is not None

    async def lock_by_id(self, chat_id: int) -> ChatDB | None:
        statement = select(self.model).where(self.model.id == chat_id).with_for_update(of=self.model)
        return await self.session.scalar(statement)

class TgChatDAO(BaseDAO[TgChatDB]):
    model = TgChatDB

    async def query_by_tg_id(self, tg_id: int):
        return await self.find_one_or_none({'tg_id':tg_id})

    async def upsert_info(self, tg_id: int, type: str, fullname: str, username: str | None):
        values = {'type': type, 'fullname': fullname, 'username': username}
        statement = insert(self.model).values(tg_id=tg_id, **values).on_conflict_do_update(
            index_elements=['tg_id'],
            set_=values | {'updated_at': func.now()},
        )
        await self.session.execute(statement)

class TgUserDAO(BaseDAO[TgUserDB]):
    model = TgUserDB

    async def query_by_tg_id(self, tg_id: int):
        return await self.find_one_or_none({'tg_id':tg_id})

    async def upsert(self, tg_id: int, fullname: str | None, username: str | None) -> TgUserDB:
        values = {'fullname': fullname, 'username': username}
        statement = insert(self.model).values(tg_id=tg_id, **values).on_conflict_do_update(
            index_elements=['tg_id'],
            set_=values | {'updated_at': func.now()},
        ).returning(self.model)
        return (await self.session.execute(statement, execution_options={'populate_existing': True})).scalar_one()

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


class AdvancementDAO(BaseDAO[AdvancementDB]):
    model = AdvancementDB

    async def existing_events(self, user_id: int):
        statement = select(
            AdvancementDB.operation, AdvancementDB.old_seq_id,
            AdvancementDB.new_seq_id, AdvancementDB.occurred_at,
        ).where(AdvancementDB.user_id == user_id)
        return (await self.session.execute(statement)).all()
    load = [
        joinedload(model.old_seq).joinedload(SequenceDB.path).joinedload(PathDB.god),
        joinedload(model.new_seq).joinedload(SequenceDB.path).joinedload(PathDB.god),
    ]

    async def list_for_user(self, user_id: int, page: int, per_page: int):
        query = (
            select(self.model)
            .options(*self.load)
            .where(self.model.user_id == user_id)
            .order_by(self.model.occurred_at.desc(), self.model.id.desc())
        )
        return await self.paginate(query, page, per_page)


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

class PathDAO(BaseDAO[PathDB]):
    model = PathDB
    load = [selectinload(model.sequence_datas)]

    async def query_by_group(self, group: str):
        try:
            query = select(self.model).join(GreatAncientDB).filter_by(group=group)
            if self.load and len(self.load) > 0:
                query = query.options(*self.load)
            result = await self.session.execute(query)
            record = result.scalars().all()
            return record
        except SQLAlchemyError as e:
            raise

    async def query_by_name(self, name: str):
        try:
            query = select(self.model).join(SequenceDB).where(SequenceDB.name.ilike(name))
            if self.load and len(self.load) > 0:
                query = query.options(*self.load)
            result = await self.session.execute(query)
            record = result.scalars().first()
            return record
        except SQLAlchemyError as e:
            raise

    async def search_by_name(self, name: str):
        try:
            query = select(self.model).join(SequenceDB).where(or_(*[func.lower(SequenceDB.name).contains(f'%{n}%') for n in name.lower().split(' ')]))
            if self.load and len(self.load) > 0:
                query = query.options(*self.load)
            result = await self.session.execute(query)
            record = result.scalars().all()
            return record
        except SQLAlchemyError as e:
            raise

    async def search_by_name_paginated(
        self,
        name: str,
        page: int | None = None,
        per_page: int = 5,
    ):
        query = (
            select(self.model)
            .join(SequenceDB)
            .where(or_(*[
                func.lower(SequenceDB.name).contains(f'%{term}%')
                for term in name.lower().split(' ')
            ]))
            .distinct()
            .order_by(self.model.id)
        )
        if self.load:
            query = query.options(*self.load)
        return await self.paginate(query, page, per_page)

    async def query_many_by_ga_id(self, ga_id: int):
        return await self.find_all({'ga_id':ga_id})

    async def query_many_by_ga_id_paginated(
        self,
        ga_id: int,
        page: int | None = None,
        per_page: int = 5,
    ):
        query = (
            select(self.model)
            .where(self.model.ga_id == ga_id)
            .order_by(self.model.id)
        )
        if self.load:
            query = query.options(*self.load)
        return await self.paginate(query, page, per_page)

    async def neighbor_paths(self, ga_id: int):
        try:
            query = select(func.count()).select_from(self.model).filter_by(ga_id=ga_id)
            result = await self.session.scalar(query)
            return result or 0
        except SQLAlchemyError as e:
            raise

class SequenceDAO(BaseDAO[SequenceDB]):
    model = SequenceDB

    async def query_by_name(self, name: str):
        return await self.find_one_or_none({'name':name})

    async def query_by_path_id(self, path_id: int, number: int):
        return await self.find_one_or_none({'path_id':path_id, 'number':number})

    async def query_many_by_path_id(self, path_id: int):
        return await self.find_all({'path_id':path_id})

    async def search_by_name_paginated(
        self,
        name: str,
        page: int | None = None,
        per_page: int = 5,
    ):
        terms = [term for term in name.casefold().split() if term]
        query = select(self.model)
        if terms:
            query = query.where(or_(*[
                func.lower(self.model.name).contains(term)
                for term in terms
            ]))
        query = query.order_by(self.model.path_id, self.model.number, self.model.id)
        if self.load:
            query = query.options(*self.load)
        return await self.paginate(query, page, per_page)

    async def query_many_by_path_id_paginated(
        self,
        path_id: int,
        page: int | None = None,
        per_page: int = 5,
    ):
        query = (
            select(self.model)
            .where(self.model.path_id == path_id)
            .order_by(self.model.number, self.model.id)
        )
        if self.load:
            query = query.options(*self.load)
        return await self.paginate(query, page, per_page)


class GreatAncientDAO(BaseDAO[GreatAncientDB]):
    model = GreatAncientDB
    load = [selectinload(model.paths).selectinload(PathDB.sequence_datas)]

    async def get_by_group(self, group: str):
        query = select(self.model).where(self.model.group == group).order_by(self.model.id)
        result = await self.session.execute(query)
        return result.scalars().all()

    async def query_by_name(self, name: str):
        try:
            query = select(self.model).where(self.model.name.ilike(name))
            if self.load and len(self.load) > 0:
                query = query.options(*self.load)
            result = await self.session.execute(query)
            record = result.scalars().first()
            return record
        except SQLAlchemyError as e:
            raise

    async def search_by_name(self, name: str):
        try:
            query = select(self.model).where(or_(*[func.lower(self.model.name).contains(f'%{n}%') for n in name.split(' ')]))
            if self.load and len(self.load) > 0:
                query = query.options(*self.load)
            result = await self.session.execute(query)
            record = result.scalars().all()
            return record
        except SQLAlchemyError as e:
            raise

    async def search_by_name_paginated(
        self,
        name: str,
        page: int | None = None,
        per_page: int = 5,
    ):
        query = select(self.model).where(or_(*[
            func.lower(self.model.name).contains(f'%{term}%')
            for term in name.split(' ')
        ])).order_by(self.model.id)
        if self.load:
            query = query.options(*self.load)
        return await self.paginate(query, page, per_page)

    async def gropus(self):
        try:
            query = select(self.model.group)
            if self.load and len(self.load) > 0:
                query = query.options(*self.load)
            result = await self.session.execute(query)
            record = result.scalars().all()
            return list(set(record))
        except SQLAlchemyError as e:
            raise

    async def groups_paginated(self, page: int | None = None, per_page: int = 5):
        query = select(self.model.group).distinct().order_by(self.model.group)
        count_query = select(func.count()).select_from(
            select(self.model.group).distinct().subquery()
        )
        count = await self.session.scalar(count_query) or 0
        if page is not None:
            query = query.offset(page * per_page).limit(per_page)
        result = await self.session.execute(query)
        return list(result.scalars().all()), count


class OrganDAO(BaseDAO[OrganDB]):
    model = OrganDB
    load = [selectinload(model.members)]

    async def claim_chronicle_restore(self, organ_id: int) -> bool:
        statement = (
            update(self.model)
            .where(self.model.id == organ_id, self.model.chronicle_restored.is_(False))
            .values(chronicle_restored=True)
            .returning(self.model.id)
        )
        return await self.session.scalar(statement) is not None

    async def lock_by_id(self, organ_id: int) -> bool:
        query = select(OrganDB.id).where(OrganDB.id == organ_id).with_for_update(key_share=True)
        return await self.session.scalar(query) is not None

    async def search_by_name(self, name: str):
        try:
            query = select(self.model).where(or_(*[func.lower(self.model.name).contains(f'%{n}%') for n in name.lower().split(' ')]))
            if self.load and len(self.load) > 0:
                query = query.options(*self.load)
            result = await self.session.execute(query)
            record = result.scalars().all()
            return record
        except SQLAlchemyError as e:
            raise

    async def search_by_name_paginated(
        self,
        name: str,
        page: int | None = None,
        per_page: int = 5,
    ):
        query = (
            select(self.model)
            .where(or_(*[
                func.lower(self.model.name).contains(f'%{term}%')
                for term in name.lower().split(' ')
            ]))
            .order_by(self.model.id)
        )
        if self.load:
            query = query.options(*self.load)
        return await self.paginate(query, page, per_page)

    async def top_by_members_paginated(
        self,
        page: int | None = None,
        per_page: int = 5,
    ):
        top_organs = (
            select(
                self.model.id.label('id'),
                func.count(MemberDB.user_id).label('member_count'),
            )
            .outerjoin(MemberDB)
            .group_by(self.model.id)
            .order_by(func.count(MemberDB.user_id).desc(), self.model.id)
            .limit(6)
            .subquery()
        )
        query = (
            select(self.model)
            .join(top_organs, self.model.id == top_organs.c.id)
            .order_by(top_organs.c.member_count.desc(), self.model.id)
        )
        if self.load:
            query = query.options(*self.load)
        return await self.paginate(query, page, per_page)

    async def top_by_created_at_paginated(
        self,
        page: int | None = None,
        per_page: int = 5,
    ):
        top_organs = (
            select(self.model.id.label('id'), self.model.created_at.label('created_at'))
            .order_by(self.model.created_at, self.model.id)
            .limit(6)
            .subquery()
        )
        query = (
            select(self.model)
            .join(top_organs, self.model.id == top_organs.c.id)
            .order_by(top_organs.c.created_at, self.model.id)
        )
        if self.load:
            query = query.options(*self.load)
        return await self.paginate(query, page, per_page)

class OrganEventDAO(BaseDAO[OrganEventDB]):
    model = OrganEventDB

    async def first_live_event_at(self, organ_id: int) -> datetime | None:
        query = select(func.min(self.model.occurred_at)).where(
            self.model.organ_id == organ_id, self.model.legacy_log_key.is_(None),
        )
        return await self.session.scalar(query)

    async def import_log_events(self, rows: list[dict]) -> int:
        statement = (
            insert(self.model)
            .values(rows)
            .on_conflict_do_nothing(index_elements=[self.model.legacy_log_key])
            .returning(self.model.id)
        )
        return len((await self.session.scalars(statement)).all())

    def record(
        self,
        organ_id: int,
        organ_name: str,
        event_type: str,
        *,
        actor_user_id: int | None,
        target_user_id: int | None = None,
        owner_only: bool = False,
        details: dict | None = None,
    ) -> None:
        self.session.add(OrganEventDB(
            organ_id=organ_id,
            organ_name=organ_name,
            event_type=event_type,
            occurred_at=datetime.now(UTC),
            actor_user_id=actor_user_id,
            target_user_id=target_user_id,
            owner_only=owner_only,
            details=details or {},
        ))

    def _visible_events(self, organ_id: int, owner: bool):
        query = select(self.model).where(self.model.organ_id == organ_id)
        if not owner:
            query = query.where(self.model.owner_only.is_(False))
        return query

    async def list_events(
        self, organ_id: int, owner: bool, page: int, per_page: int, event_type: str | None,
        *, participant_id: int | None = None,
        occurred_from: datetime | None = None, occurred_before: datetime | None = None,
    ) -> tuple[list[OrganEventDB], int]:
        query = self._visible_events(organ_id, owner)
        if event_type is not None:
            query = query.where(self.model.event_type == event_type)
        if participant_id is not None:
            query = query.where(or_(
                self.model.actor_user_id == participant_id, self.model.target_user_id == participant_id,
            ))
        if occurred_from is not None:
            query = query.where(self.model.occurred_at >= occurred_from)
        if occurred_before is not None:
            query = query.where(self.model.occurred_at < occurred_before)
        return await self.paginate(query.order_by(self.model.occurred_at.desc(), self.model.id.desc()), page, per_page)

    async def get_event(self, organ_id: int, owner: bool, event_id: int) -> OrganEventDB | None:
        query = self._visible_events(organ_id, owner).where(self.model.id == event_id)
        return await self.session.scalar(query)


class MemberDAO(BaseDAO[MemberDB]):
    model = MemberDB

    async def get_organ_id(self, user_id: int) -> int | None:
        return await self.session.scalar(select(MemberDB.organ_id).where(MemberDB.user_id == user_id))

    async def query_by_user_id(self, user_id: int):
        return await self.find_one_or_none({'user_id':user_id})

    async def get_owner(self, organ_id: int):
        return await self.find_one_or_none({'organ_id':organ_id, 'rank':0})

    async def get_members(self, organ_id: int):
        return await self.find_all({'organ_id':organ_id})

class NewsPaperDAO(BaseDAO[NewsPaperDB]):
    model = NewsPaperDB
    load = [selectinload(model.readers), selectinload(model.readers).selectinload(ReaderDB.user)]

    async def search_by_name(self, name: str):
        try:
            query = select(self.model).where(or_(*[func.lower(self.model.name).contains(f'%{n}%') for n in name.lower().split(' ')]))
            if self.load and len(self.load) > 0:
                query = query.options(*self.load)
            result = await self.session.execute(query)
            record = result.scalars().all()
            return record
        except SQLAlchemyError as e:
            raise

    async def search_by_name_paginated(
        self,
        name: str,
        page: int | None = None,
        per_page: int = 5,
    ):
        query = (
            select(self.model)
            .where(or_(*[
                func.lower(self.model.name).contains(f'%{term}%')
                for term in name.lower().split(' ')
            ]))
            .order_by(self.model.id)
        )
        if self.load:
            query = query.options(*self.load)
        return await self.paginate(query, page, per_page)

    async def get_for_user_paginated(
        self,
        user_id: int,
        page: int | None = None,
        per_page: int = 5,
        editors_only: bool = False,
    ):
        query = (
            select(self.model)
            .join(ReaderDB)
            .where(ReaderDB.user_id == user_id)
        )
        if editors_only:
            editor_rank = func.coalesce(
                self.model._setting['editor_rank'].as_integer(),
                EDITOR_RANK,
            )
            query = query.where(ReaderDB.rank <= editor_rank)
        query = query.order_by(self.model.id)
        if self.load:
            query = query.options(*self.load)
        return await self.paginate(query, page, per_page)

    async def get_for_subscribe_paginated(
        self,
        user_id: int,
        page: int | None = None,
        per_page: int = 5,
    ):
        subscribed = (
            select(ReaderDB.id)
            .where(
                ReaderDB.news_paper_id == self.model.id,
                ReaderDB.user_id == user_id,
                ReaderDB.user_id == user_id,
            )
            .exists()
        )
        query = select(self.model).where(~subscribed).order_by(self.model.id)
        if self.load:
            query = query.options(*self.load)
        return await self.paginate(query, page, per_page)

class ReaderDAO(BaseDAO[ReaderDB]):
    model = ReaderDB
    load = [selectinload(model.user)]

    async def query_by_user_id(self, user_id: int):
        return await self.find_one_or_none({'user_id':user_id})

    async def get_owner(self, organ_id: int):
        return await self.find_one_or_none({'news_paper_id':organ_id, 'rank':0})

    async def get_members(self, organ_id: int):
        return await self.find_all({'news_paper_id':organ_id})

    async def get_readers_by_paper_id_paginated(
        self,
        news_paper_id: int,
        page: int | None = None,
        per_page: int = 5,
    ):
        query = (
            select(self.model)
            .where(self.model.news_paper_id == news_paper_id)
            .order_by(self.model.rank, self.model.user_id)
        )
        if self.load:
            query = query.options(*self.load)
        return await self.paginate(query, page, per_page)

class PlayerDAO(BaseDAO[PlayerDB]):
    model = PlayerDB

class EruditeDAO(BaseDAO[EruditeDB]):
    model = EruditeDB

class QuestionDAO(BaseDAO[QuestionDB]):
    model = QuestionDB
    load = [selectinload(model.answers)]

    def _questions_query(self):
        query = select(self.model).order_by(self.model.id)
        if self.load:
            query = query.options(*self.load)
        return query

    def _matches_text(self, term: str):
        return or_(
            func.lower(self.model.body).contains(term, autoescape=True),
            func.lower(func.coalesce(self.model.description, '')).contains(term, autoescape=True),
        )

    def _matches_content(self, term: str):
        tags = case((func.json_typeof(self.model.tags) == 'array', self.model.tags))
        tag = func.json_array_elements_text(tags).column_valued('question_tag')
        matching_tag = select(1).where(func.lower(tag).contains(term, autoescape=True)).exists()
        return or_(self._matches_text(term), matching_tag)

    async def search_paginated(self, value: str, page: int | None = None, per_page: int = 5):
        query = self._questions_query().where(
            self.model.is_hidden.is_(False),
            self.model.is_deleted.is_(False),
            self._matches_text(value.strip().lower()),
        )
        return await self.paginate(query, page, per_page)

    async def find_all_paginated(self, filters: dict | None = None, page: int | None = None, per_page: int = 5):
        query = self._questions_query().where(
            self.model.is_hidden.is_(False),
            self.model.is_deleted.is_(False),
        ).filter_by(**(filters or {}))
        return await self.paginate(query, page, per_page)

    async def find_for_user_paginated(self, user_id: int, page: int | None = None, per_page: int = 5):
        query = (
            self._questions_query()
            .join(EruditeDB, self.model.author_id == EruditeDB.id)
            .join(PlayerDB, EruditeDB.player_id == PlayerDB.id)
            .where(
                PlayerDB.user_id == user_id,
                self.model.is_deleted.is_(False),
            )
        )
        return await self.paginate(query, page, per_page)

    async def find_random(self):
        query = self._questions_query().order_by(None).order_by(func.random()).limit(1)
        result = await self.session.execute(query)
        return result.unique().scalars().first()

    async def find_random_with_answer_counts(
        self,
        correct_count: int,
        incorrect_count: int,
        erudite_id: int,
        answered_after: datetime,
        incorrect_answered_after: datetime,
        difficulty: int | None = None,
        min_difficulty: int | None = None,
        max_difficulty: int | None = None,
        tag: str | None = None,
        *,
        include: list[str] | None = None,
        exclude: list[str] | None = None,
    ):
        correct_answers_query = (
            select(func.count(AnswerQuestionDB.id))
            .where(
                AnswerQuestionDB.question_id == self.model.id,
                AnswerQuestionDB.is_correct.is_(True),
            )
        )
        recent_answer = (
            select(ResultsQuestionDB.id)
            .where(
                ResultsQuestionDB.answer_id == AnswerQuestionDB.id,
                ResultsQuestionDB.erudite_id == erudite_id,
                ResultsQuestionDB.created_at >= answered_after,
            )
            .exists()
        )
        recent_incorrect_answer = (
            select(ResultsQuestionDB.id)
            .join(AnswerQuestionDB, ResultsQuestionDB.answer_id == AnswerQuestionDB.id)
            .where(
                AnswerQuestionDB.question_id == self.model.id,
                AnswerQuestionDB.is_correct.is_(False),
                ResultsQuestionDB.erudite_id == erudite_id,
                ResultsQuestionDB.created_at >= incorrect_answered_after,
            )
            .correlate(self.model)
            .exists()
        )
        correct_answers_count = (
            correct_answers_query
            .where(~recent_answer)
            .correlate(self.model)
            .scalar_subquery()
        )
        incorrect_answers_count = (
            select(func.count(AnswerQuestionDB.id))
            .where(
                AnswerQuestionDB.question_id == self.model.id,
                AnswerQuestionDB.is_correct.is_(False),
            )
            .correlate(self.model)
            .scalar_subquery()
        )
        query = (
            self._questions_query()
            .where(
                self.model.is_hidden.is_(False),
                self.model.is_deleted.is_(False),
                correct_answers_count >= correct_count,
                incorrect_answers_count >= incorrect_count,
                ~recent_incorrect_answer,
            )
            .order_by(None)
            .order_by(func.random())
            .limit(1)
        )
        if difficulty is not None:
            query = query.where(self.model.difficulty == difficulty)
        if min_difficulty is not None:
            query = query.where(self.model.difficulty >= min_difficulty)
        if max_difficulty is not None:
            query = query.where(self.model.difficulty <= max_difficulty)
        if tag is not None:
            query = query.where(
                func.lower(cast(self.model.tags, String)).contains(tag.strip().lower(), autoescape=True)
            )
        included_terms = (term.strip().lower() for term in include or ())
        excluded_terms = (term.strip().lower() for term in exclude or ())
        query = query.where(
            *(self._matches_content(term) for term in included_terms if term),
            *(~self._matches_content(term) for term in excluded_terms if term),
        )
        result = await self.session.execute(query)
        return result.unique().scalars().first()

    async def recently_answered_correct_ids(
        self,
        erudite_id: int,
        question_id: int,
        answered_after: datetime,
    ):
        query = (
            select(AnswerQuestionDB.id)
            .join(ResultsQuestionDB, ResultsQuestionDB.answer_id == AnswerQuestionDB.id)
            .where(
                AnswerQuestionDB.question_id == question_id,
                AnswerQuestionDB.is_correct.is_(True),
                ResultsQuestionDB.erudite_id == erudite_id,
                ResultsQuestionDB.created_at >= answered_after,
            )
        )
        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def answer_statistics(self, question_id: int):
        query = (
            select(
                AnswerQuestionDB.id,
                AnswerQuestionDB.body,
                AnswerQuestionDB.is_correct,
                func.count(ResultsQuestionDB.id).label('count'),
            )
            .outerjoin(ResultsQuestionDB, ResultsQuestionDB.answer_id == AnswerQuestionDB.id)
            .where(AnswerQuestionDB.question_id == question_id)
            .group_by(AnswerQuestionDB.id, AnswerQuestionDB.body, AnswerQuestionDB.is_correct)
            .order_by(AnswerQuestionDB.id)
        )
        result = await self.session.execute(query)
        return list(result.all())

class AnswerQuestionDAO(BaseDAO[AnswerQuestionDB]):
    model = AnswerQuestionDB

class ResultsQuestionDAO(BaseDAO[ResultsQuestionDB]):
    model = ResultsQuestionDB

    async def last_answered_at(self, erudite_id: int, answer_id: int):
        query = (
            select(func.max(self.model.created_at))
            .where(
                self.model.erudite_id == erudite_id,
                self.model.answer_id == answer_id,
            )
        )
        return await self.session.scalar(query)

    async def statistics_by_user(self, user_id: int):
        query = (
            select(AnswerQuestionDB.is_correct, func.count(self.model.id))
            .join(EruditeDB, self.model.erudite_id == EruditeDB.id)
            .join(PlayerDB, EruditeDB.player_id == PlayerDB.id)
            .join(AnswerQuestionDB, self.model.answer_id == AnswerQuestionDB.id)
            .where(PlayerDB.user_id == user_id)
            .group_by(AnswerQuestionDB.is_correct)
        )
        result = await self.session.execute(query)
        return dict(result.all())


class ItemSketchDAO(BaseDAO[ItemSketchDB]):
    model = ItemSketchDB

    async def query_by_tag(self, tag: str):
        return await self.find_one_or_none({'tag': tag})


class InventoryDAO(BaseDAO[InventoryDB]):
    model = InventoryDB

    async def query_by_user_id(self, user_id: int):
        return await self.find_one_or_none({'user_id': user_id})

    async def query_by_warehouse_id(self, warehouse_id: int):
        return await self.find_one_or_none({'warehouse_id': warehouse_id})


class WarehouseDAO(BaseDAO[WarehouseDB]):
    model = WarehouseDB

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


class WarehouseAccessDAO(BaseDAO[WarehouseAccessDB]):
    model = WarehouseAccessDB


class ItemDAO(BaseDAO[ItemDB]):
    model = ItemDB
    load = [joinedload(model.sketch)]

    async def query_stacks(self, inventory_id: int, sketch_id: int):
        query = (
            select(self.model)
            .where(self.model.inventory_id == inventory_id, self.model.sketch_id == sketch_id)
            .order_by(self.model.id)
            .options(*self.load)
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
        count = await self.session.scalar(select(func.count()).select_from(totals))
        if page is not None:
            query = query.offset(page * per_page).limit(per_page)
        return (await self.session.execute(query)).all(), count



class DAO:
    def __init__(self, session: AsyncSession):
        if type(session) != AsyncSession:
            raise TypeError('This session is not AsyncSession')
        self.session = session
        self.user = UserDAO(self.session)
        self.chat = ChatDAO(self.session)
        self.tgchat = TgChatDAO(self.session)
        self.tguser = TgUserDAO(self.session)
        self.ds_user = DsUserDAO(self.session)
        self.ds_server = DsServerDAO(self.session)
        self.beyonder = BeyonderDAO(self.session)
        self.advancement = AdvancementDAO(self.session)
        self.user_metrics = UserMetricsDAO(self.session)
        self.path = PathDAO(self.session)
        self.sequence = SequenceDAO(self.session)
        self.greatancient = GreatAncientDAO(self.session)
        self.organ = OrganDAO(self.session)
        self.organ_event = OrganEventDAO(self.session)
        self.member = MemberDAO(self.session)
        self.news_paper = NewsPaperDAO(self.session)
        self.reader = ReaderDAO(self.session)
        self.player = PlayerDAO(self.session)
        self.erudite = EruditeDAO(self.session)
        self.question = QuestionDAO(self.session)
        self.answer_question = AnswerQuestionDAO(self.session)
        self.results_question = ResultsQuestionDAO(self.session)
        self.item_sketch = ItemSketchDAO(self.session)
        self.inventory = InventoryDAO(self.session)
        self.warehouse = WarehouseDAO(self.session)
        self.warehouse_access = WarehouseAccessDAO(self.session)
        self.item = ItemDAO(self.session)
        self.promo_code = PromoCodeDAO(self.session)

    async def record_organ_account_removal(self, user_id: int, *, actor_user_id: int, reason: str) -> None:
        organ_id = await self.member.get_organ_id(user_id)
        if organ_id is None or not await self.organ.lock_by_id(organ_id):
            return
        query = (
            select(OrganDB.name, MemberDB.rank, MemberDB.titul)
            .join(MemberDB, MemberDB.organ_id == OrganDB.id)
            .where(OrganDB.id == organ_id, MemberDB.user_id == user_id)
        )
        row = (await self.session.execute(query)).one_or_none()
        if row is not None:
            self.organ_event.record(
                organ_id, row.name, 'member_account_removed',
                actor_user_id=actor_user_id, target_user_id=user_id,
                details={'reason': reason, 'old_rank': row.rank, 'old_title': row.titul},
            )

    async def flush(self):
        await self.session.flush()  

    async def commit(self):
        await self.session.commit()    

    async def close(self):
        await self.session.close()        
        
    async def rollback(self):
        await self.session.rollback()  

    @classmethod
    def update_object(self, record, values: dict):
        return BaseDAO.update_obj(record, values)
