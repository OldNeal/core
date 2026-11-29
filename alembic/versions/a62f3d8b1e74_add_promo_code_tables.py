"""Add promo code tables.

Revision ID: a62f3d8b1e74
Revises: c4a91d7e2f10
Create Date: 2026-11-28
"""

import sqlalchemy as sa
from alembic import op


revision = 'a62f3d8b1e74'
down_revision = 'c4a91d7e2f10'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'PromoCodeDB',
        sa.Column('code', sa.String(), nullable=False, unique=True),
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        'PromoCodeRedemptionDB',
        sa.Column('promo_code_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(['promo_code_id'], ['PromoCodeDB.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['UserDB.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('promo_code_id', 'user_id', name='uq_promo_code_redemption_code_user'),
    )
    op.create_index('ix_PromoCodeRedemptionDB_user_id', 'PromoCodeRedemptionDB', ['user_id'])
    op.create_table(
        'PromoCodeItemDB',
        sa.Column('promo_code_id', sa.Integer(), nullable=False),
        sa.Column('sketch_id', sa.Integer(), nullable=False),
        sa.Column('quantity', sa.Integer(), nullable=False),
        sa.Column('data', sa.JSON(), nullable=False),
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(['promo_code_id'], ['PromoCodeDB.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['sketch_id'], ['ItemSketchDB.id']),
        sa.CheckConstraint('quantity > 0', name='ck_promo_code_item_positive_quantity'),
    )
    op.create_index('ix_PromoCodeItemDB_promo_code_id', 'PromoCodeItemDB', ['promo_code_id'])


def downgrade() -> None:
    op.drop_table('PromoCodeItemDB')
    op.drop_table('PromoCodeRedemptionDB')
    op.drop_table('PromoCodeDB')
