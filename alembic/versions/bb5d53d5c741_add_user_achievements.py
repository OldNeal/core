import sqlalchemy as sa
from alembic import op


revision = 'bb5d53d5c741'
down_revision = 'a6e9a1f2c4b8'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'UserAchievementDB',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('UserDB.id', ondelete='CASCADE'), nullable=False),
        sa.Column('achievement_code', sa.String(64), nullable=False),
        sa.Column('points', sa.Integer(), nullable=False),
        sa.Column('showcase_position', sa.Integer()),
        sa.UniqueConstraint('user_id', 'achievement_code'),
        sa.UniqueConstraint('user_id', 'showcase_position'),
        sa.CheckConstraint('showcase_position BETWEEN 1 AND 3', name='ck_achievement_showcase_position'),
    )
    op.create_table(
        'AchievementWalletDB',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('UserDB.id', ondelete='CASCADE'), nullable=False, unique=True),
        sa.Column('balance', sa.BigInteger(), server_default='0', nullable=False),
        sa.Column('total_earned', sa.BigInteger(), server_default='0', nullable=False),
        sa.Column('total_spent', sa.BigInteger(), server_default='0', nullable=False),
        sa.CheckConstraint('balance >= 0', name='ck_achievement_wallet_balance'),
    )


def downgrade():
    op.drop_table('AchievementWalletDB')
    op.drop_table('UserAchievementDB')
