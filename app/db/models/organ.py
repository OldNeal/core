from datetime import date, datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, JSON, String, UniqueConstraint, inspect, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.db.models.main import UserDB

DEFAULT_WAREHOUSE_NAME = 'Общий склад'


class OrganDB(Base):
    name: Mapped[str] = mapped_column(String(50))
    chronicle_restored: Mapped[bool] = mapped_column(server_default=text('false'))
    emodzi: Mapped[str | None] = mapped_column(default=None)
    custom_emodzi_id: Mapped[str | None] = mapped_column(default=None)
    description: Mapped[str | None] = mapped_column(default=None)
    members: Mapped[list['MemberDB']] = relationship('MemberDB', uselist=True, lazy='select', back_populates='organ', cascade='all, delete-orphan')
    _setting: Mapped[dict] = mapped_column(JSON, name='setting', default={})
            
    @property
    def owner(self):
        for member in self.members:
            if member.rank == 0:
                return member

    @property
    def setting(self):
        return {'name':self.name, 'emodzi':self.emodzi, 'custom_emodzi_id':self.custom_emodzi_id, 'description':self.description} | self._setting

    @setting.setter
    def setting(self, value: dict):
        self._setting = value
        return {'name':self.name, 'emodzi':self.emodzi, 'custom_emodzi_id':self.custom_emodzi_id, 'description':self.description} | self._setting

    @classmethod
    def default_rank_name(cls):
        return {
        '9':'Новичок',
        '8':'Участник',
        '7':'Участник',
        '6':'Участник',
        '5':'Участник',
        '4':'Старший',
        '3':'Старший',
        '2':'Советник',
        '1':'Советник',
        '0':'Глава',
    }

    @property
    def rank_names(self) -> dict[int, str]:
        return {int(k):v for k,v in self.setting.get('rank_names', self.default_rank_name()).items()}

    @property
    def is_load_members(self):
        return 'members' in inspect(self).unloaded

class MemberDB(Base):
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('UserDB.id'))
    user: Mapped['UserDB'] = relationship('UserDB', uselist=False, lazy='select', back_populates='member')
    titul: Mapped[str | None] = mapped_column(String(30))
    organ_id: Mapped[int] = mapped_column(ForeignKey('OrganDB.id'))
    organ: Mapped[OrganDB] = relationship('OrganDB', uselist=False, lazy='joined')
    rank: Mapped[int] = mapped_column(default=9)
    
    @property
    def rank_name(self):
        return self.organ.rank_names.get(self.rank, 'Участник')


class OrganEventDB(Base):
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    # Historical IDs remain valid even after the related records are deleted.
    organ_id: Mapped[int] = mapped_column()
    organ_name: Mapped[str] = mapped_column(String(50))
    event_type: Mapped[str] = mapped_column(String(40))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    actor_user_id: Mapped[int | None]
    target_user_id: Mapped[int | None]
    owner_only: Mapped[bool] = mapped_column(default=False)
    details: Mapped[dict] = mapped_column(JSONB, default=dict)
    legacy_log_key: Mapped[str | None] = mapped_column(String(64), unique=True)

    __table_args__ = (Index('ix_organ_event_organ_time', organ_id, occurred_at.desc(), id.desc()),)


class WarehouseDB(Base):
    organ_id: Mapped[int] = mapped_column(ForeignKey('OrganDB.id', ondelete='CASCADE'), index=True)
    name: Mapped[str] = mapped_column(String(50))
    setting: Mapped[dict] = mapped_column(JSON, default=dict, server_default=text("'{}'"))


class OrganQuestWeekDB(Base):
    week_start: Mapped[date] = mapped_column(unique=True)
    code: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(80))
    kind: Mapped[str] = mapped_column(String(20))
    target: Mapped[int]
    participants: Mapped[int]
    reward: Mapped[int]


class OrganQuestProgressDB(Base):
    week_id: Mapped[int] = mapped_column(ForeignKey('OrganQuestWeekDB.id'))
    # Keep the weekly result after the organization or its members leave.
    organ_id: Mapped[int]
    organ_name: Mapped[str] = mapped_column(String(50))
    points: Mapped[int] = mapped_column(BigInteger, default=0)
    completions: Mapped[int] = mapped_column(BigInteger, default=0)
    progress: Mapped[int] = mapped_column(BigInteger, default=0)
    contributions: Mapped[dict] = mapped_column(JSON().with_variant(JSONB(), 'postgresql'), default=dict)

    __table_args__ = (
        UniqueConstraint('week_id', 'organ_id', name='uq_organ_quest_progress_week_organ'),
        Index('ix_organ_quest_progress_ranking', week_id, points.desc(), progress.desc(), 'organ_id'),
    )


class WarehouseAccessDB(Base):
    warehouse_id: Mapped[int] = mapped_column(ForeignKey('WarehouseDB.id', ondelete='CASCADE'))
    member_id: Mapped[int] = mapped_column(ForeignKey('MemberDB.id', ondelete='CASCADE'), index=True)
    view: Mapped[bool | None]
    deposit: Mapped[bool | None]
    withdraw: Mapped[bool | None]

    __table_args__ = (
        UniqueConstraint('warehouse_id', 'member_id', name='uq_warehouse_access_member'),
    )
