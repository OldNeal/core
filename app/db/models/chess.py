from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, JSON, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.db.models.player import PlayerDB


class ChessPlayerDB(Base):
    player_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('PlayerDB.id', ondelete='CASCADE'), unique=True)
    player: Mapped['PlayerDB'] = relationship(back_populates='chess')
    games: Mapped[list['ChessGameDB']] = relationship(back_populates='player', cascade='all, delete-orphan', passive_deletes=True)


class ChessGameDB(Base):
    chess_player_id: Mapped[int] = mapped_column(ForeignKey('ChessPlayerDB.id', ondelete='CASCADE'), index=True)
    player: Mapped[ChessPlayerDB] = relationship(back_populates='games')
    opponent_user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey('UserDB.id', ondelete='CASCADE'), index=True, default=None)
    invite_token: Mapped[str | None] = mapped_column(String(24), default=None)
    owner_color: Mapped[str | None] = mapped_column(String(6), default=None)
    opponent_color: Mapped[str | None] = mapped_column(String(6), default=None)
    owner_is_white: Mapped[bool] = mapped_column(Boolean, default=True, server_default='true')
    game: Mapped[dict] = mapped_column(JSON)
    selected: Mapped[str | None] = mapped_column(String(2), default=None)
    status: Mapped[str] = mapped_column(String(16), default='active', server_default='active')
    result: Mapped[str | None] = mapped_column(String(32), default=None)
    winner: Mapped[bool | None] = mapped_column(Boolean, default=None)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)
