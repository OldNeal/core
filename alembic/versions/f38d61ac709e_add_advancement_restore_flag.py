import sqlalchemy as sa
from alembic import op


revision = 'f38d61ac709e'
down_revision = 'b7c42e91d605'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        'UserDB',
        sa.Column('advancement_restored', sa.Boolean(), server_default=sa.false(), nullable=False),
    )


def downgrade():
    op.drop_column('UserDB', 'advancement_restored')
