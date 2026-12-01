import sqlalchemy as sa
from alembic import op


revision = 'a640f2b187de'
down_revision = 'f38d61ac709e'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'UserMetricsDB',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('UserDB.id', ondelete='CASCADE'), nullable=False, unique=True),
        sa.Column('message_points', sa.BigInteger(), server_default='0', nullable=False),
        sa.Column('answer_points', sa.BigInteger(), server_default='0', nullable=False),
        sa.Column('question_author_points', sa.BigInteger(), server_default='0', nullable=False),
        sa.Column('messages', sa.BigInteger(), server_default='0', nullable=False),
        sa.Column('questions_created', sa.BigInteger(), server_default='0', nullable=False),
        sa.Column('last_active_day', sa.Date()),
        sa.Column('activity_streak_length', sa.Integer(), server_default='0', nullable=False),
        sa.Column('longest_activity_streak', sa.Integer(), server_default='0', nullable=False),
        sa.Column('answers_by_difficulty', sa.JSON(), server_default='{}', nullable=False),
        sa.Column('history_restored', sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.create_table(
        'UserActivityDayDB',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('UserDB.id', ondelete='CASCADE'), nullable=False),
        sa.Column('day', sa.Date(), nullable=False),
        sa.UniqueConstraint('user_id', 'day'),
    )
    op.add_column('QuestionDB', sa.Column('achievement_tracked', sa.Boolean(), server_default=sa.false(), nullable=False))
    op.add_column('ResultsQuizDB', sa.Column('achievement_difficulty', sa.Integer(), nullable=True))


def downgrade():
    op.drop_column('ResultsQuizDB', 'achievement_difficulty')
    op.drop_column('QuestionDB', 'achievement_tracked')
    op.drop_table('UserActivityDayDB')
    op.drop_table('UserMetricsDB')
