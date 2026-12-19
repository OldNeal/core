"""Shift quiz ratings to a 1000-point starting scale."""
from alembic import op
import sqlalchemy as sa

revision = 'd402e8ac917b'
down_revision = 'c639ad10e21f'
branch_labels = None
depends_on = None


def upgrade():
    for table in ('QuestionDB', 'EruditeDB'):
        op.execute(sa.text(f'UPDATE "{table}" SET rating = rating - 500'))
        op.alter_column(table, 'rating', server_default='1000', existing_type=sa.Float(), existing_nullable=False)


def downgrade():
    for table in ('QuestionDB', 'EruditeDB'):
        op.execute(sa.text(f'UPDATE "{table}" SET rating = rating + 500'))
        op.alter_column(table, 'rating', server_default='1500', existing_type=sa.Float(), existing_nullable=False)
