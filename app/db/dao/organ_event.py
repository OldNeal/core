from app.db.dao.base import BaseDAO
from app.db.models.organ import OrganEventDB
from sqlalchemy import select, func, or_
from sqlalchemy.dialects.postgresql import insert
from datetime import UTC, datetime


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
