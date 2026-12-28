"""Add organization weekly quests and warehouse quest points."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = 'e71f4c92a830'
down_revision = 'd90c2f78a615'
branch_labels = None
depends_on = None


def timestamps():
    return (
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )


def upgrade():
    op.add_column('WarehouseDB', sa.Column('quest_points', sa.BigInteger(), nullable=False, server_default='0'))
    op.create_table(
        'OrganQuestWeekDB',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('week_start', sa.Date(), nullable=False, unique=True),
        sa.Column('code', sa.String(40), nullable=False),
        sa.Column('name', sa.String(80), nullable=False),
        sa.Column('kind', sa.String(20), nullable=False),
        sa.Column('target', sa.Integer(), nullable=False),
        sa.Column('participants', sa.Integer(), nullable=False),
        sa.Column('reward', sa.Integer(), nullable=False),
        *timestamps(),
    )
    op.create_table(
        'OrganQuestProgressDB',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('week_id', sa.Integer(), sa.ForeignKey('OrganQuestWeekDB.id'), nullable=False),
        sa.Column('organ_id', sa.Integer(), nullable=False),
        sa.Column('organ_name', sa.String(50), nullable=False),
        sa.Column('points', sa.BigInteger(), nullable=False),
        sa.Column('completions', sa.BigInteger(), nullable=False),
        sa.Column('progress', sa.BigInteger(), nullable=False),
        sa.Column('contributions', postgresql.JSONB(), nullable=False),
        *timestamps(),
        sa.UniqueConstraint('week_id', 'organ_id', name='uq_organ_quest_progress_week_organ'),
    )
    op.create_index(
        'ix_organ_quest_progress_ranking', 'OrganQuestProgressDB',
        ['week_id', sa.text('points DESC'), sa.text('progress DESC'), sa.text('organ_id ASC')],
    )


def downgrade():
    op.drop_index('ix_organ_quest_progress_ranking', table_name='OrganQuestProgressDB')
    op.drop_table('OrganQuestProgressDB')
    op.drop_table('OrganQuestWeekDB')
    op.drop_column('WarehouseDB', 'quest_points')
