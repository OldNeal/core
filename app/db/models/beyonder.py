from sqlalchemy import ForeignKey, Integer, ARRAY, BigInteger, DateTime, Index, CheckConstraint, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from decimal import Decimal, ROUND_HALF_DOWN
from app.db.base import Base
from datetime import datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.db.models.main import UserDB
from app.logic.seq import sequences

class SequenceDB(Base):
    name: Mapped[str]
    number: Mapped[int]
    hash: Mapped[str | None] = mapped_column(unique=True, nullable=True)
    path_id: Mapped[int | None] = mapped_column(ForeignKey('PathDB.id'))    
    path: Mapped['PathDB'] = relationship('PathDB', uselist=False, lazy='joined', back_populates='sequence_datas', cascade='all')
    _rsp_factor: Mapped[int | None] = mapped_column(name='rsp_factor', default=1, nullable=True)

    @property
    def rsp_factor(self):
        return self._rsp_factor if not self._rsp_factor is None else 1

    @property
    def all_rsp_factor(self):
        return self.rsp_factor*self.path.rsp_factor

    @property
    def in_dict(self):
        return ['_rsp_factor']

    @property
    def rsp(self):
        return sequences.get(self.number).rsp*self.all_rsp_factor

class PathDB(Base):
    hash: Mapped[str | None] = mapped_column(unique=True, nullable=True)
    ga_id: Mapped[int] = mapped_column(ForeignKey('GreatAncientDB.id'))
    ga: Mapped['GreatAncientDB'] = relationship('GreatAncientDB', uselist=False, lazy='joined', back_populates='paths', cascade='all')
    sequence_datas: Mapped[list['SequenceDB']] = relationship('SequenceDB', uselist=True, lazy='select', back_populates='path', cascade='all')
    emodzi: Mapped[str | None] = mapped_column(default=None)
    custom_emodzi_id: Mapped[str | None] = mapped_column(default=None)
    god: Mapped[SequenceDB] = relationship('SequenceDB', uselist=False, lazy='joined', primaryjoin="and_(foreign(PathDB.id) == SequenceDB.path_id, SequenceDB.number == 0)", viewonly=True)
    _rsp_factor: Mapped[int | None] = mapped_column(name='rsp_factor', default=1, nullable=True)

    @property
    def rsp_factor(self):
        return self._rsp_factor if not self._rsp_factor is None else 1
    
    @property
    def sequences(self):
        return {s.number:s for s in self.sequence_datas} | {-1:self.ga}

    @property
    def name(self):
        return self.god.name

    @property
    def group(self):
        return self.ga.group

    @property
    def in_dict(self):
        return ['_rsp_factor']

    def model_dump(self):
        return {'name':self.name} | super().model_dump()
    
class PathAffinityDB(Base):
    __table_args__ = (
        CheckConstraint('path_id < other_path_id', name='ck_path_affinity_order'),
        CheckConstraint('percent >= 0 AND percent <= 100', name='ck_path_affinity_percent'),
        UniqueConstraint('path_id', 'other_path_id', name='uq_path_affinity_pair'),
    )

    path_id: Mapped[int] = mapped_column(ForeignKey('PathDB.id', ondelete='CASCADE'))
    other_path_id: Mapped[int] = mapped_column(ForeignKey('PathDB.id', ondelete='CASCADE'))
    percent: Mapped[int]


class GreatAncientDB(Base):
    name: Mapped[str]
    group: Mapped[str]
    hash: Mapped[str | None] = mapped_column(unique=True, nullable=True)
    paths: Mapped[list['PathDB']] = relationship('PathDB', uselist=True, lazy='select', back_populates='ga', cascade='all')
    emodzi: Mapped[str | None] = mapped_column(default=None)
    custom_emodzi_id: Mapped[str | None] = mapped_column(default=None)
    
    @property
    def number(self):
        return -1

class BeyonderDB(Base):
    user_id: Mapped[int] = mapped_column(ForeignKey('UserDB.id'))
    user: Mapped['UserDB'] = relationship('UserDB', uselist=False, lazy='select', back_populates='beyonder')
    seq_id: Mapped[int | None] = mapped_column(ForeignKey('SequenceDB.id'), nullable=True)
    seq: Mapped[SequenceDB] = relationship('SequenceDB', uselist=False, lazy='joined')
    ga_id: Mapped[int | None] = mapped_column(ForeignKey('GreatAncientDB.id'), nullable=True)
    ga: Mapped[GreatAncientDB] = relationship('GreatAncientDB', uselist=False, lazy='select')
    last_upseq: Mapped[datetime | None]
    next_upseq: Mapped[datetime | None]
    is_die: Mapped[bool] = mapped_column(default=False)
    _study_points: Mapped[int | None] = mapped_column(name='study_points', default=0, nullable=True)
    
    @property
    def seq_number(self):
        return -1 if self.ga_id else self.seq.number
    
    @property
    def seq_name(self):
        return self.ga.name if self.ga_id else self.seq.name

    @property
    def emodzi(self):
        return self.ga.emodzi if self.ga_id else self.seq.path.emodzi
    
    @property
    def custom_emodzi_id(self):
        return self.ga.custom_emodzi_id if self.ga_id else self.seq.path.custom_emodzi_id

    @property    
    def upseq_date(self):
        return (self.next_upseq - datetime.now()) if self.next_upseq else None

    def precenty_upseq(self, paths: int | None = None):
        return 1 - (Decimal(self.upseq_date.total_seconds()) / Decimal(sequences.get(self.seq_number).total_seconds() * (paths or 1))).quantize(Decimal('0.0001'), ROUND_HALF_DOWN) if self.next_upseq and self.seq_number >= 0 else None
 
    @property
    def path_name(self):
        return self.seq.path.god.name

    @property
    def study_points(self):
        return self._study_points if self._study_points else 0

    @study_points.setter
    def study_points(self, points: int):
        self._study_points = points
        return self._study_points 

    def math_study_method_action(self, study_points: int, paths: int | None = None):
        return (Decimal(study_points) / Decimal(self.rsp(paths))).quantize(Decimal('0.0001'), ROUND_HALF_DOWN)
 
    def study_method_action(self, paths: int | None = None):
        return self.math_study_method_action(self.study_points, paths)

    def precent_study_method_action(self, paths: int | None = None):
        return self.study_method_action(paths) * 100

    def rsp(self, paths: int | None = None):
        return self.seq.rsp if self.seq_number > -1 or paths is None else self.seq.rsp*paths


class MadnessClockDB(Base):
    last_tick: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    elapsed_days: Mapped[int] = mapped_column(default=0)


class AdvancementDB(Base):
    user_id: Mapped[int] = mapped_column(ForeignKey('UserDB.id', ondelete='CASCADE'))
    user: Mapped['UserDB'] = relationship(back_populates='advancement_history')

    old_seq_id: Mapped[int | None] = mapped_column(ForeignKey('SequenceDB.id'))
    old_ga_id: Mapped[int | None] = mapped_column(ForeignKey('GreatAncientDB.id'))
    new_seq_id: Mapped[int | None] = mapped_column(ForeignKey('SequenceDB.id'))
    new_ga_id: Mapped[int | None] = mapped_column(ForeignKey('GreatAncientDB.id'))

    old_seq: Mapped[SequenceDB | None] = relationship(foreign_keys=[old_seq_id], lazy='joined')
    old_ga: Mapped[GreatAncientDB | None] = relationship(foreign_keys=[old_ga_id], lazy='joined')
    new_seq: Mapped[SequenceDB | None] = relationship(foreign_keys=[new_seq_id], lazy='joined')
    new_ga: Mapped[GreatAncientDB | None] = relationship(foreign_keys=[new_ga_id], lazy='joined')

    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    operation: Mapped[str]
    is_admin: Mapped[bool]
    manual: Mapped[bool]
    note: Mapped[str | None]

    __table_args__ = (Index('ix_advancement_user_time', 'user_id', 'occurred_at', 'id'),)
