"""Add personal effect rewards to promo codes."""
from alembic import op
import sqlalchemy as sa

revision = 'd14f9a127bca'
down_revision = 'c91d0bf752aa'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'PromoCodeBuffDB',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column('promo_code_id', sa.Integer(), sa.ForeignKey('PromoCodeDB.id', ondelete='CASCADE'), nullable=False),
        sa.Column('definition', sa.String(100), nullable=False),
        sa.Column('magnitude', sa.Float(), nullable=False),
        sa.Column('duration_seconds', sa.BigInteger()),
        sa.Column('uses', sa.Integer()),
        sa.UniqueConstraint('promo_code_id', 'definition', name='uq_promo_code_buff_definition'),
        sa.CheckConstraint('duration_seconds > 0', name='ck_promo_buff_duration'),
        sa.CheckConstraint('uses > 0', name='ck_promo_buff_uses'),
    )
    op.create_index('ix_PromoCodeBuffDB_promo_code_id', 'PromoCodeBuffDB', ['promo_code_id'])


def downgrade():
    op.drop_table('PromoCodeBuffDB')
