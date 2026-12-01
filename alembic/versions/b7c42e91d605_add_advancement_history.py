import sqlalchemy as sa
from alembic import op


revision = 'b7c42e91d605'
down_revision = 'a47e3c2b190d'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'AdvancementDB',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('UserDB.id', ondelete='CASCADE'), nullable=False),
        sa.Column('occurred_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('old_seq_id', sa.Integer(), sa.ForeignKey('SequenceDB.id'), nullable=True),
        sa.Column('old_ga_id', sa.Integer(), sa.ForeignKey('GreatAncientDB.id'), nullable=True),
        sa.Column('new_seq_id', sa.Integer(), sa.ForeignKey('SequenceDB.id'), nullable=True),
        sa.Column('new_ga_id', sa.Integer(), sa.ForeignKey('GreatAncientDB.id'), nullable=True),
        sa.Column('operation', sa.String(), nullable=False),
        sa.Column('is_admin', sa.Boolean(), nullable=False),
        sa.Column('manual', sa.Boolean(), nullable=False),
        sa.Column('note', sa.String(), nullable=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
    )
    op.create_index('ix_advancement_user_time', 'AdvancementDB', ['user_id', 'occurred_at', 'id'])


def downgrade():
    op.drop_index('ix_advancement_user_time', table_name='AdvancementDB')
    op.drop_table('AdvancementDB')
