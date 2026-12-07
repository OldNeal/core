import sqlalchemy as sa
from alembic import op


revision = 'd8b721ae307c'
down_revision = 'a2c43fbe901d'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('OrganDB', sa.Column('chronicle_restored', sa.Boolean(), server_default=sa.false(), nullable=False))


def downgrade():
    op.drop_column('OrganDB', 'chronicle_restored')
