"""Store chess invitations and color choices."""

import sqlalchemy as sa
from alembic import op

revision = 'f431ac87b209'
down_revision = 'e213c87ab940'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('ChessGameDB', sa.Column('invite_token', sa.String(24), nullable=True))
    op.add_column('ChessGameDB', sa.Column('owner_color', sa.String(6), nullable=True))
    op.add_column('ChessGameDB', sa.Column('opponent_color', sa.String(6), nullable=True))
    op.add_column('ChessGameDB', sa.Column('owner_is_white', sa.Boolean(), server_default=sa.true(), nullable=False))


def downgrade():
    for name in ('owner_is_white', 'opponent_color', 'owner_color', 'invite_token'):
        op.drop_column('ChessGameDB', name)
