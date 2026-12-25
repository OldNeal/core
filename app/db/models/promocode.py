from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, ForeignKey, Integer, JSON, UniqueConstraint, Float, String, BigInteger, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.models.item import ItemSketchDB

if TYPE_CHECKING:
    from app.db.models.main import UserDB


class PromoCodeDB(Base):
    __table_args__ = (
        CheckConstraint('total_activation_limit >= 0', name='ck_promo_code_total_activation_limit'),
        CheckConstraint('user_activation_limit >= 0', name='ck_promo_code_user_activation_limit'),
        CheckConstraint('activation_cooldown_seconds >= 0', name='ck_promo_code_activation_cooldown'),
    )

    code: Mapped[str] = mapped_column(unique=True)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey('UserDB.id', ondelete='SET NULL'))
    total_activation_limit: Mapped[int | None]
    total_activation_count: Mapped[int] = mapped_column(default=0, server_default='0')
    user_activation_limit: Mapped[int | None] = mapped_column(
        Integer().evaluates_none(),
        server_default='1',
    )
    activation_cooldown_seconds: Mapped[int] = mapped_column(server_default='0')
    redemptions: Mapped[list['PromoCodeRedemptionDB']] = relationship(
        back_populates='promo_code',
        cascade='all, delete-orphan',
        passive_deletes=True,
    )
    items: Mapped[list['PromoCodeItemDB']] = relationship(
        back_populates='promo_code',
        cascade='all, delete-orphan',
        passive_deletes=True,
    )

    buffs: Mapped[list['PromoCodeBuffDB']] = relationship(
        back_populates='promo_code', cascade='all, delete-orphan', passive_deletes=True,
    )

class PromoCodeRedemptionDB(Base):
    __table_args__ = (
        UniqueConstraint('promo_code_id', 'user_id', name='uq_promo_code_redemption_code_user'),
        CheckConstraint('activation_count > 0', name='ck_promo_code_redemption_activation_count'),
    )

    promo_code_id: Mapped[int] = mapped_column(ForeignKey('PromoCodeDB.id', ondelete='CASCADE'))
    promo_code: Mapped[PromoCodeDB] = relationship(back_populates='redemptions', lazy='joined')
    user_id: Mapped[int] = mapped_column(ForeignKey('UserDB.id', ondelete='CASCADE'), index=True)
    user: Mapped['UserDB'] = relationship(back_populates='promo_code_redemptions')
    activation_count: Mapped[int] = mapped_column(server_default='1')
    last_activated_at: Mapped[datetime] = mapped_column(server_default=func.now())


class PromoCodeItemDB(Base):
    __table_args__ = (
        CheckConstraint('quantity > 0', name='ck_promo_code_item_positive_quantity'),
    )

    promo_code_id: Mapped[int] = mapped_column(
        ForeignKey('PromoCodeDB.id', ondelete='CASCADE'),
        index=True,
    )
    promo_code: Mapped[PromoCodeDB] = relationship(back_populates='items')
    sketch_id: Mapped[int] = mapped_column(ForeignKey('ItemSketchDB.id'))
    sketch: Mapped[ItemSketchDB] = relationship(lazy='joined')
    quantity: Mapped[int] = mapped_column(default=1)
    data: Mapped[dict] = mapped_column(JSON, default=dict)


class PromoCodeBuffDB(Base):
    __table_args__ = (
        UniqueConstraint('promo_code_id', 'definition', name='uq_promo_code_buff_definition'),
        CheckConstraint('duration_seconds > 0', name='ck_promo_buff_duration'),
        CheckConstraint('uses > 0', name='ck_promo_buff_uses'),
    )
    promo_code_id: Mapped[int] = mapped_column(ForeignKey('PromoCodeDB.id', ondelete='CASCADE'), index=True)
    promo_code: Mapped[PromoCodeDB] = relationship(back_populates='buffs')
    definition: Mapped[str] = mapped_column(String(100))
    magnitude: Mapped[float] = mapped_column(Float)
    duration_seconds: Mapped[int | None] = mapped_column(BigInteger)
    uses: Mapped[int | None]

    @property
    def name(self):
        from app.logic.buff_catalog import CATALOG
        definition = CATALOG.get(self.definition)
        return definition.name if definition else self.definition

    @property
    def bonus(self):
        from app.logic.buff import _bonus
        from app.logic.buff_catalog import CATALOG
        definition = CATALOG.get(self.definition)
        return _bonus(definition, self.magnitude) if definition else str(self.magnitude)
