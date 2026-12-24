import sqlalchemy as sa
from alembic import op


revision = '8bb3ad91fc32'
down_revision = 'a31d02c874be'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('UserDB', sa.Column('madness_points', sa.Integer(), server_default='0', nullable=False))
    op.add_column('UserDB', sa.Column('madness_bonus', sa.Integer(), server_default='0', nullable=False))
    op.add_column('UserDB', sa.Column('madness_protected_until', sa.DateTime(timezone=True)))
    op.add_column('UserDB', sa.Column('madness_previous_seq_id', sa.Integer()))
    op.create_foreign_key('fk_user_madness_previous_seq', 'UserDB', 'SequenceDB', ['madness_previous_seq_id'], ['id'])
    op.create_check_constraint(
        'ck_user_madness_nonnegative', 'UserDB', 'madness_points >= 0 AND madness_bonus >= 0',
    )
    op.create_table(
        'MadnessClockDB',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('last_tick', sa.DateTime(timezone=True), nullable=False),
        sa.Column('elapsed_days', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
    )


def downgrade():
    op.drop_table('MadnessClockDB')
    op.drop_constraint('ck_user_madness_nonnegative', 'UserDB', type_='check')
    op.drop_constraint('fk_user_madness_previous_seq', 'UserDB', type_='foreignkey')
    for column in ('madness_previous_seq_id', 'madness_protected_until', 'madness_bonus', 'madness_points'):
        op.drop_column('UserDB', column)
