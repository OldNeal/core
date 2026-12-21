"""Добавить параметры предметов."""

import sqlalchemy as sa
from alembic import op

revision = 'a31d02c874be'
down_revision = 'b798dc3eb64a'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('ItemSketchDB', sa.Column('parameters', sa.JSON(), server_default=sa.text("'{}'"), nullable=False))


def downgrade():
    op.drop_column('ItemSketchDB', 'parameters')
