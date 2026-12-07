import sqlalchemy as sa
from alembic import op


revision = 'a6c042fe391b'
down_revision = 'f2e5ad7dc041'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        'WarehouseDB',
        sa.Column('setting', sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
    )


def downgrade():
    op.drop_column('WarehouseDB', 'setting')
