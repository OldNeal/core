import sqlalchemy as sa
from alembic import op


# Заполните идентификаторы по текущей цепочке Alembic.
revision = 'replace_revision'
down_revision = 'replace_parent_revision'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'SampleDB',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('name', sa.String(100), nullable=False),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
    )


def downgrade():
    op.drop_table('SampleDB')
