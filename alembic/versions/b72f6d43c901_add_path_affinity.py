"""Add configurable affinity between pairs of paths."""
from alembic import op
import sqlalchemy as sa

revision = 'b72f6d43c901'
down_revision = 'a27e631d0c42'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'PathAffinityDB',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column('path_id', sa.Integer(), sa.ForeignKey('PathDB.id', ondelete='CASCADE'), nullable=False),
        sa.Column('other_path_id', sa.Integer(), sa.ForeignKey('PathDB.id', ondelete='CASCADE'), nullable=False),
        sa.Column('percent', sa.Integer(), nullable=False),
        sa.CheckConstraint('path_id < other_path_id', name='ck_path_affinity_order'),
        sa.CheckConstraint('percent >= 0 AND percent <= 100', name='ck_path_affinity_percent'),
        sa.UniqueConstraint('path_id', 'other_path_id', name='uq_path_affinity_pair'),
    )


def downgrade():
    op.drop_table('PathAffinityDB')
