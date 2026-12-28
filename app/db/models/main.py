from datetime import datetime
from sqlalchemy import String, ARRAY, BigInteger, ForeignKey, JSON, Integer, false, DateTime, CheckConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base
from app.db.models.achievement import AchievementWalletDB, UserAchievementDB, UserMetricsDB
from app.db.models.beyonder import AdvancementDB, BeyonderDB
from app.db.models.organ import MemberDB
from app.db.models.newspaper import ReaderDB
from app.db.models.player import PlayerDB
from app.db.models.item import InventoryDB
from app.db.models.promocode import PromoCodeRedemptionDB

class TgUserDB(Base):
    tg_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    fullname: Mapped[str | None] = mapped_column(default=None)
    username: Mapped[str | None] = mapped_column(default=None)
    data: Mapped[dict | None] = mapped_column(JSON, default=None)

class TgChatDB(Base):
    tg_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    type: Mapped[str]
    fullname: Mapped[str]
    username: Mapped[str | None] = mapped_column(default=None)
    data: Mapped[dict | None] = mapped_column(JSON, default=None)

class DsServerDB(Base):
    ds_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    name: Mapped[str]


class DsUserDB(Base):
    ds_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    username: Mapped[str]
    global_name: Mapped[str | None]
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey('UserDB.id', ondelete='SET NULL'), unique=True,
    )


class UserDB(Base):
    tg_id: Mapped[int | None] = mapped_column(BigInteger, unique=True, default=None)
    _name: Mapped[str | None] = mapped_column(name='name', default=None)
    emodzi: Mapped[str | None] = mapped_column(default=None)
    custom_emodzi_id: Mapped[str | None] = mapped_column(default=None)
    description: Mapped[str | None] = mapped_column(default=None)
    _setting: Mapped[dict | None] = mapped_column(JSON, name='setting', default={}, nullable=True)
    is_ban: Mapped[bool] = mapped_column(default=False)
    advancement_restored: Mapped[bool] = mapped_column(server_default=false())
    madness_points: Mapped[int] = mapped_column(default=0, server_default='0')
    madness_bonus: Mapped[int] = mapped_column(default=0, server_default='0')
    madness_protected_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    clarity_ready_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    madness_previous_seq_id: Mapped[int | None] = mapped_column(ForeignKey('SequenceDB.id'))
    __table_args__ = (
        CheckConstraint('madness_points >= 0 AND madness_bonus >= 0', name='ck_user_madness_nonnegative'),
    )
    
    tg_user: Mapped[TgUserDB | None] = relationship(TgUserDB, uselist=False, lazy='joined', primaryjoin="foreign(TgUserDB.tg_id) == UserDB.tg_id", cascade='all')
    ds_user: Mapped[DsUserDB | None] = relationship(lazy='joined')
    beyonder: Mapped[BeyonderDB | None] = relationship('BeyonderDB', uselist=False, lazy='joined', back_populates='user', cascade='all, delete-orphan')
    advancement_history: Mapped[list[AdvancementDB]] = relationship(
        back_populates='user', cascade='all, delete-orphan', passive_deletes=True,
    )
    member: Mapped[MemberDB | None] = relationship('MemberDB', uselist=False, lazy='joined', back_populates='user', cascade='all, delete-orphan')
    player: Mapped[PlayerDB | None] = relationship('PlayerDB', uselist=False, lazy='joined', back_populates='user', cascade='all, delete-orphan')
    readers: Mapped[list['ReaderDB']] = relationship('ReaderDB', uselist=True, lazy='select', back_populates='user', cascade='all, delete-orphan')
    inventory: Mapped[InventoryDB | None] = relationship('InventoryDB', uselist=False, lazy='joined', back_populates='user', cascade='all, delete-orphan')
    achievement_metrics: Mapped[UserMetricsDB | None] = relationship(lazy='select', passive_deletes='all')
    achievements: Mapped[list[UserAchievementDB]] = relationship(lazy='select', passive_deletes='all')
    achievement_wallet: Mapped[AchievementWalletDB | None] = relationship(lazy='select', passive_deletes='all')
    promo_code_redemptions: Mapped[list[PromoCodeRedemptionDB]] = relationship(
        back_populates='user',
        cascade='all, delete-orphan',
        passive_deletes=True,
    )
 
    @property
    def name(self):
        if self._name is not None:
            return self._name
        telegram = self.tg_user.fullname if self.tg_user else None
        discord = (self.ds_user.global_name or self.ds_user.username) if self.ds_user else None
        if (self._setting or {}).get('name_source') == 'discord':
            return discord or telegram
        return telegram or discord

    @name.setter
    def name(self, value: str | None):
        self._name = value
        return value

    @property
    def setting(self):
        return {'name':self.name, 'emodzi':self.emodzi, 'custom_emodzi_id':self.custom_emodzi_id, 'description':self.description} | (self._setting or {})

    @setting.setter
    def setting(self, value: dict):
        self._setting = value
        return {'name':self.name, 'emodzi':self.emodzi, 'custom_emodzi_id':self.custom_emodzi_id, 'description':self.description} | (self._setting or {})

    @property
    def news_papers(self):
        return {reader.news_paper_id:reader.news_paper for reader in self.readers}

    @property
    def news_papers_where_editor(self):
        return {reader.news_paper_id:reader.news_paper for reader in self.readers if reader.is_editor}

    @property
    def readers_by_news_paper_id(self):
        return {reader.news_paper_id:reader for reader in self.readers}

    @property
    def ds_id(self) -> int | None:
        return self.ds_user.ds_id if self.ds_user is not None else None

class ChatDB(Base):
    tg_id: Mapped[int | None] = mapped_column(BigInteger, unique=True, default=None)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey('UserDB.id', name='fk_chat_owner', ondelete='SET NULL'))
    _setting: Mapped[dict] = mapped_column(JSON, name='setting', default=dict, server_default='{}')
    tg_chat: Mapped[TgChatDB | None] = relationship(TgChatDB, uselist=False, lazy='joined', primaryjoin="foreign(TgChatDB.tg_id) == ChatDB.tg_id")
    is_ban: Mapped[bool] = mapped_column(default=False)

    @property
    def setting(self) -> dict:
        settings = dict(self._setting or {})
        if 'message_ttl_seconds' in settings:
            seconds = settings.pop('message_ttl_seconds')
            settings.setdefault('message_ttl_minutes', (seconds + 59) // 60 if seconds is not None else None)
        return settings

    @setting.setter
    def setting(self, value: dict) -> None:
        self._setting = value
