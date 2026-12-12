import sqlalchemy as sa
from alembic import op


revision = 'f19b30c7e2a4'
down_revision = 'bb5d53d5c741'
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        INSERT INTO "ItemSketchDB" (name, tag, hash, description, emodzi, data, actions)
        VALUES ('Очки достижений', 'achievement_point', 'f19b30c7e2a44152a53fe117c18d9951',
                'Получаются за выполнение достижений.', '🏅', '{}', '{}')
    """)
    op.execute("""
        INSERT INTO "InventoryDB" (user_id)
        SELECT wallet.user_id FROM "AchievementWalletDB" AS wallet
        WHERE wallet.balance > 0
          AND NOT EXISTS (SELECT 1 FROM "InventoryDB" WHERE user_id = wallet.user_id)
    """)
    op.execute("""
        INSERT INTO "ItemDB" (inventory_id, sketch_id, quantity, data)
        SELECT inventory.id, sketch.id, LEAST(wallet.balance - chunk, 2147483647), '{}'
        FROM "AchievementWalletDB" AS wallet
        JOIN LATERAL (
            SELECT id FROM "InventoryDB" WHERE user_id = wallet.user_id ORDER BY id LIMIT 1
        ) AS inventory ON true
        JOIN "ItemSketchDB" AS sketch ON sketch.tag = 'achievement_point'
        CROSS JOIN LATERAL generate_series(0::bigint, wallet.balance - 1, 2147483647::bigint) AS chunks(chunk)
    """)
    op.drop_constraint('ck_achievement_wallet_balance', 'AchievementWalletDB', type_='check')
    op.drop_column('AchievementWalletDB', 'balance')


def downgrade():
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM "ItemDB" AS item
                JOIN "ItemSketchDB" AS sketch ON sketch.id = item.sketch_id
                JOIN "InventoryDB" AS inventory ON inventory.id = item.inventory_id
                WHERE sketch.tag = 'achievement_point' AND inventory.user_id IS NULL
            ) THEN
                RAISE EXCEPTION 'Перед откатом переместите очки достижений со складов в личные инвентари';
            END IF;
        END $$;
    """)
    op.add_column('AchievementWalletDB', sa.Column('balance', sa.BigInteger(), server_default='0', nullable=False))
    op.create_check_constraint('ck_achievement_wallet_balance', 'AchievementWalletDB', 'balance >= 0')
    op.execute("""
        INSERT INTO "AchievementWalletDB" (user_id, balance)
        SELECT inventory.user_id, SUM(item.quantity)
        FROM "ItemDB" AS item
        JOIN "ItemSketchDB" AS sketch ON sketch.id = item.sketch_id
        JOIN "InventoryDB" AS inventory ON inventory.id = item.inventory_id
        WHERE sketch.tag = 'achievement_point'
        GROUP BY inventory.user_id
        ON CONFLICT (user_id) DO UPDATE SET balance = EXCLUDED.balance
    """)
    op.execute("""
        DELETE FROM "ItemDB" WHERE sketch_id IN (SELECT id FROM "ItemSketchDB" WHERE tag = 'achievement_point')
    """)
    op.execute("""DELETE FROM "ItemSketchDB" WHERE tag = 'achievement_point'""")
