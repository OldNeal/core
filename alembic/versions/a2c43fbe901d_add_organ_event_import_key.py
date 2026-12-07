import sqlalchemy as sa
from alembic import op


revision = 'a2c43fbe901d'
down_revision = 'a6c042fe391b'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('OrganEventDB', sa.Column('legacy_log_key', sa.String(64), nullable=True))
    op.create_unique_constraint('OrganEventDB_legacy_log_key_key', 'OrganEventDB', ['legacy_log_key'])


def downgrade():
    op.drop_constraint('OrganEventDB_legacy_log_key_key', 'OrganEventDB', type_='unique')
    op.drop_column('OrganEventDB', 'legacy_log_key')
