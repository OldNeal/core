from sqlalchemy import BigInteger, ForeignKey, Index, JSON, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class GameSessionDB(Base):
    chat_id: Mapped[int] = mapped_column(BigInteger)
    thread_id: Mapped[int] = mapped_column(BigInteger, server_default='0')
    game: Mapped[str]
    version: Mapped[int]
    state: Mapped[dict] = mapped_column(JSON().with_variant(JSONB, 'postgresql'))
    active: Mapped[bool]

    __table_args__ = (
        Index(
            'uq_game_active_topic', 'chat_id', 'thread_id', unique=True,
            postgresql_where=text('active'), sqlite_where=text('active'),
        ),
    )


class GameSnapshotDB(Base):
    session_id: Mapped[int] = mapped_column(ForeignKey('GameSessionDB.id'))
    version: Mapped[int]
    state: Mapped[dict] = mapped_column(JSON().with_variant(JSONB, 'postgresql'))

    __table_args__ = (UniqueConstraint('session_id', 'version', name='uq_game_snapshot_version'),)
