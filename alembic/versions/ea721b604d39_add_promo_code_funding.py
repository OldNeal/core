"""Add promo code ownership and reserved rewards."""
import sqlalchemy as sa
from alembic import op

revision = 'ea721b604d39'
down_revision = 'f5b8a27d9c31'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('PromoCodeDB', sa.Column('owner_id', sa.Integer(), nullable=True))
    op.create_foreign_key(
        'fk_promo_code_owner', 'PromoCodeDB', 'UserDB', ['owner_id'], ['id'], ondelete='SET NULL',
    )
    op.add_column('PromoCodeItemDB', sa.Column('remaining_quantity', sa.Integer(), server_default='0', nullable=False))
    op.create_check_constraint('ck_promo_code_item_remaining', 'PromoCodeItemDB', 'remaining_quantity >= 0')


def downgrade():
    op.drop_constraint('ck_promo_code_item_remaining', 'PromoCodeItemDB', type_='check')
    op.drop_column('PromoCodeItemDB', 'remaining_quantity')
    op.drop_constraint('fk_promo_code_owner', 'PromoCodeDB', type_='foreignkey')
    op.drop_column('PromoCodeDB', 'owner_id')
