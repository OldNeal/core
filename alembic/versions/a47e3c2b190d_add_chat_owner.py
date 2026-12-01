"""Add chat ownership."""

import sqlalchemy as sa
from alembic import op


revision = 'a47e3c2b190d'
down_revision = '3d8a7f1c2b94'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('ChatDB', sa.Column('owner_id', sa.Integer(), nullable=True))
    op.create_foreign_key('fk_chat_owner', 'ChatDB', 'UserDB', ['owner_id'], ['id'], ondelete='SET NULL')


def downgrade() -> None:
    op.drop_constraint('fk_chat_owner', 'ChatDB', type_='foreignkey')
    op.drop_column('ChatDB', 'owner_id')
