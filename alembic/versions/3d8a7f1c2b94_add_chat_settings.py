"""Add chat settings."""

import sqlalchemy as sa
from alembic import op


revision = '3d8a7f1c2b94'
down_revision = 'ca719e2d603b'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('ChatDB', sa.Column('setting', sa.JSON(), nullable=False, server_default='{}'))


def downgrade() -> None:
    op.drop_column('ChatDB', 'setting')
