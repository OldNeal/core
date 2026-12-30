"""Store game sessions and their versioned snapshots."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = 'd8428cb72ef1'
down_revision = 'a47e91d6c201'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'GameSessionDB',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('chat_id', sa.BigInteger(), nullable=False),
        sa.Column('thread_id', sa.BigInteger(), server_default='0', nullable=False),
        sa.Column('game', sa.String(), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('state', JSONB(), nullable=False),
        sa.Column('active', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
    )
    op.create_index(
        'uq_game_active_topic', 'GameSessionDB', ['chat_id', 'thread_id'],
        unique=True, postgresql_where=sa.text('active'),
    )
    op.create_table(
        'GameSnapshotDB',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('session_id', sa.Integer(), sa.ForeignKey('GameSessionDB.id'), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('state', JSONB(), nullable=False),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('session_id', 'version', name='uq_game_snapshot_version'),
    )


def downgrade():
    op.drop_table('GameSnapshotDB')
    op.drop_table('GameSessionDB')
