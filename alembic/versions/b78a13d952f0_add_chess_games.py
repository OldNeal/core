"""Persist chess players and games."""
from alembic import op
import sqlalchemy as sa

revision = 'b78a13d952f0'
down_revision = 'f8c672a3de10'
branch_labels = None
depends_on = None


def columns():
    return [sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
            sa.Column('updated_at', sa.DateTime(), server_default=sa.func.now(), nullable=False)]


def upgrade():
    op.create_table('ChessPlayerDB', *columns(),
        sa.Column('player_id', sa.BigInteger(), sa.ForeignKey('PlayerDB.id', ondelete='CASCADE'), nullable=False, unique=True))
    op.create_table('ChessGameDB', *columns(),
        sa.Column('chess_player_id', sa.Integer(), sa.ForeignKey('ChessPlayerDB.id', ondelete='CASCADE'), nullable=False),
        sa.Column('game', sa.JSON(), nullable=False),
        sa.Column('selected', sa.String(2), nullable=True),
        sa.Column('status', sa.String(16), server_default='active', nullable=False),
        sa.Column('result', sa.String(32), nullable=True),
        sa.Column('winner', sa.Boolean(), nullable=True),
        sa.Column('finished_at', sa.DateTime(), nullable=True))
    op.create_index('ix_ChessGameDB_chess_player_id', 'ChessGameDB', ['chess_player_id'])


def downgrade():
    op.drop_index('ix_ChessGameDB_chess_player_id', table_name='ChessGameDB')
    op.drop_table('ChessGameDB')
    op.drop_table('ChessPlayerDB')
