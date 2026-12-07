import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB


revision = '7ad31bf8e406'
down_revision = 'f063fdb528ec'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'OrganEventDB',
        sa.Column('id', sa.BigInteger(), primary_key=True),
        sa.Column('organ_id', sa.Integer(), nullable=False),
        sa.Column('organ_name', sa.String(50), nullable=False),
        sa.Column('event_type', sa.String(40), nullable=False),
        sa.Column('occurred_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('actor_user_id', sa.Integer(), nullable=True),
        sa.Column('target_user_id', sa.Integer(), nullable=True),
        sa.Column('owner_only', sa.Boolean(), nullable=False),
        sa.Column('details', JSONB(), nullable=False),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
    )
    op.create_index(
        'ix_organ_event_organ_time', 'OrganEventDB',
        ['organ_id', sa.text('occurred_at DESC'), sa.text('id DESC')],
    )


def downgrade():
    op.drop_index('ix_organ_event_organ_time', table_name='OrganEventDB')
    op.drop_table('OrganEventDB')
