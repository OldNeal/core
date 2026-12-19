"""Add the invited player to chess games."""
from alembic import op
import sqlalchemy as sa

revision = 'e213c87ab940'
down_revision = 'd402e8ac917b'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('ChessGameDB', sa.Column('opponent_user_id', sa.BigInteger(), nullable=True))
    op.create_foreign_key('fk_chess_game_opponent', 'ChessGameDB', 'UserDB', ['opponent_user_id'], ['id'], ondelete='CASCADE')
    op.create_index('ix_ChessGameDB_opponent_user_id', 'ChessGameDB', ['opponent_user_id'])


def downgrade():
    op.drop_index('ix_ChessGameDB_opponent_user_id', table_name='ChessGameDB')
    op.drop_constraint('fk_chess_game_opponent', 'ChessGameDB', type_='foreignkey')
    op.drop_column('ChessGameDB', 'opponent_user_id')
