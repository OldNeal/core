import sqlalchemy as sa
from alembic import op


revision = 'f063fdb528ec'
down_revision = 'd31cbff21a70'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'DsServerDB',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('ds_id', sa.BigInteger(), nullable=False, unique=True),
        sa.Column('name', sa.String(), nullable=False),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        'DsUserDB',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('ds_id', sa.BigInteger(), nullable=False, unique=True),
        sa.Column('username', sa.String(), nullable=False),
        sa.Column('global_name', sa.String(), nullable=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('UserDB.id', ondelete='SET NULL'), unique=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
    )


def downgrade():
    op.drop_table('DsUserDB')
    op.drop_table('DsServerDB')
