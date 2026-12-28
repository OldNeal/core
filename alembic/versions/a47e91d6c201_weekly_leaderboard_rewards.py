"""Record each weekly leaderboard payout in the same transaction as rewards."""
from alembic import op
import sqlalchemy as sa

revision = 'a47e91d6c201'
down_revision = 'd24b7109fa35'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'WeeklyLeaderboardPayout',
        sa.Column('week_start', sa.Date(), primary_key=True),
        sa.Column('results', sa.JSON(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )


def downgrade():
    op.drop_table('WeeklyLeaderboardPayout')
