"""Use paid activation limits instead of reward balances."""
import sqlalchemy as sa
from alembic import op

revision = 'ca719e2d603b'
down_revision = 'ea721b604d39'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        'PromoCodeDB',
        sa.Column('total_activation_count', sa.Integer(), server_default='0', nullable=False),
    )
    op.execute("""
        UPDATE "PromoCodeDB" p
        SET total_activation_count = (
            SELECT COALESCE(SUM(r.activation_count), 0)
            FROM "PromoCodeRedemptionDB" r WHERE r.promo_code_id = p.id
        )
    """)
    # Preserve the number of prepaid activations for existing promo codes.
    op.execute("""
        UPDATE "PromoCodeDB" p
        SET total_activation_limit = p.total_activation_count + LEAST(
            GREATEST(COALESCE(p.total_activation_limit - p.total_activation_count,
                (SELECT MIN(i.remaining_quantity / i.quantity)
                 FROM "PromoCodeItemDB" i WHERE i.promo_code_id = p.id)), 0),
            COALESCE((SELECT MIN(i.remaining_quantity / i.quantity)
                      FROM "PromoCodeItemDB" i WHERE i.promo_code_id = p.id), 0)
        )
    """)
    # Return any surplus left by earlier limit reductions.
    op.execute("""
        INSERT INTO "InventoryDB" (user_id)
        SELECT DISTINCT p.owner_id FROM "PromoCodeDB" p
        JOIN "PromoCodeItemDB" i ON i.promo_code_id = p.id
        WHERE p.owner_id IS NOT NULL
          AND i.remaining_quantity > (p.total_activation_limit - p.total_activation_count) * i.quantity
          AND NOT EXISTS (SELECT 1 FROM "InventoryDB" v WHERE v.user_id = p.owner_id)
    """)
    op.execute("""
        INSERT INTO "ItemDB" (inventory_id, sketch_id, quantity, data)
        SELECT (SELECT MIN(v.id) FROM "InventoryDB" v WHERE v.user_id = p.owner_id),
               i.sketch_id,
               i.remaining_quantity - (p.total_activation_limit - p.total_activation_count) * i.quantity,
               i.data
        FROM "PromoCodeItemDB" i JOIN "PromoCodeDB" p ON p.id = i.promo_code_id
        WHERE p.owner_id IS NOT NULL
          AND i.remaining_quantity > (p.total_activation_limit - p.total_activation_count) * i.quantity
    """)
    op.drop_constraint('ck_promo_code_item_remaining', 'PromoCodeItemDB', type_='check')
    op.drop_column('PromoCodeItemDB', 'remaining_quantity')


def downgrade():
    op.add_column(
        'PromoCodeItemDB',
        sa.Column('remaining_quantity', sa.Integer(), server_default='0', nullable=False),
    )
    op.execute("""
        UPDATE "PromoCodeItemDB" i
        SET remaining_quantity = GREATEST(p.total_activation_limit - p.total_activation_count, 0) * i.quantity
        FROM "PromoCodeDB" p WHERE p.id = i.promo_code_id
    """)
    op.create_check_constraint('ck_promo_code_item_remaining', 'PromoCodeItemDB', 'remaining_quantity >= 0')
    op.drop_column('PromoCodeDB', 'total_activation_count')
