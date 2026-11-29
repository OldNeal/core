"""Add promo code activation settings and usage counters.

Revision ID: f5b8a27d9c31
Revises: a62f3d8b1e74
Create Date: 2026-11-28
"""

import sqlalchemy as sa
from alembic import op


revision = 'f5b8a27d9c31'
down_revision = 'a62f3d8b1e74'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('PromoCodeDB', sa.Column('total_activation_limit', sa.Integer(), nullable=True))
    op.add_column(
        'PromoCodeDB',
        sa.Column('user_activation_limit', sa.Integer(), server_default='1', nullable=True),
    )
    op.add_column(
        'PromoCodeDB',
        sa.Column('activation_cooldown_seconds', sa.Integer(), server_default='0', nullable=False),
    )
    op.create_check_constraint(
        'ck_promo_code_total_activation_limit', 'PromoCodeDB', 'total_activation_limit >= 0',
    )
    op.create_check_constraint(
        'ck_promo_code_user_activation_limit', 'PromoCodeDB', 'user_activation_limit >= 0',
    )
    op.create_check_constraint(
        'ck_promo_code_activation_cooldown', 'PromoCodeDB', 'activation_cooldown_seconds >= 0',
    )

    op.add_column(
        'PromoCodeRedemptionDB',
        sa.Column('activation_count', sa.Integer(), server_default='1', nullable=False),
    )
    op.add_column(
        'PromoCodeRedemptionDB',
        sa.Column('last_activated_at', sa.DateTime(), nullable=True),
    )
    redemptions = sa.table(
        'PromoCodeRedemptionDB',
        sa.column('created_at', sa.DateTime()),
        sa.column('last_activated_at', sa.DateTime()),
    )
    op.execute(redemptions.update().values(last_activated_at=redemptions.c.created_at))
    op.alter_column(
        'PromoCodeRedemptionDB',
        'last_activated_at',
        existing_type=sa.DateTime(),
        nullable=False,
        server_default=sa.func.now(),
    )
    op.create_check_constraint(
        'ck_promo_code_redemption_activation_count', 'PromoCodeRedemptionDB', 'activation_count > 0',
    )


def downgrade() -> None:
    op.drop_constraint(
        'ck_promo_code_redemption_activation_count', 'PromoCodeRedemptionDB', type_='check',
    )
    op.drop_column('PromoCodeRedemptionDB', 'last_activated_at')
    op.drop_column('PromoCodeRedemptionDB', 'activation_count')
    op.drop_constraint('ck_promo_code_activation_cooldown', 'PromoCodeDB', type_='check')
    op.drop_constraint('ck_promo_code_user_activation_limit', 'PromoCodeDB', type_='check')
    op.drop_constraint('ck_promo_code_total_activation_limit', 'PromoCodeDB', type_='check')
    op.drop_column('PromoCodeDB', 'activation_cooldown_seconds')
    op.drop_column('PromoCodeDB', 'user_activation_limit')
    op.drop_column('PromoCodeDB', 'total_activation_limit')
