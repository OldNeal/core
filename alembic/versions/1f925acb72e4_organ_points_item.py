"""Move organization quest rewards into warehouse inventories."""

import sqlalchemy as sa
from alembic import op


revision = '1f925acb72e4'
down_revision = 'e71f4c92a830'
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        INSERT INTO "ItemSketchDB" (name, tag, hash, description, emodzi, data, actions, parameters)
        VALUES ('Очки организации', 'organ_point', '1f925acb72e44981bd34c152fe1d0937',
                'Награда за выполнение недельных квестов организации.', '🏛️', '{}', '{}',
                '{"usable": false, "consumable": false, "player_transfer_allowed": false, "promocode_allowed": false}')
    """)
    op.execute("""
        INSERT INTO "InventoryDB" (warehouse_id)
        SELECT id FROM "WarehouseDB" WHERE quest_points > 0
        ON CONFLICT (warehouse_id) DO NOTHING
    """)
    op.execute("""
        INSERT INTO "ItemDB" (inventory_id, sketch_id, quantity, data)
        SELECT inventory.id, sketch.id, LEAST(warehouse.quest_points - offset_amount, 2147483647), '{}'
        FROM "WarehouseDB" AS warehouse
        JOIN "InventoryDB" AS inventory ON inventory.warehouse_id = warehouse.id
        JOIN "ItemSketchDB" AS sketch ON sketch.tag = 'organ_point'
        CROSS JOIN LATERAL generate_series(0::bigint, warehouse.quest_points - 1, 2147483647) AS offset_amount
        WHERE warehouse.quest_points > 0
    """)
    op.drop_column('WarehouseDB', 'quest_points')


def downgrade():
    op.add_column('WarehouseDB', sa.Column('quest_points', sa.BigInteger(), nullable=False, server_default='0'))
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM "ItemDB" AS item
                JOIN "InventoryDB" AS inventory ON inventory.id = item.inventory_id
                JOIN "ItemSketchDB" AS sketch ON sketch.id = item.sketch_id
                WHERE sketch.tag = 'organ_point' AND inventory.warehouse_id IS NULL
            ) THEN
                RAISE EXCEPTION 'Очки организации найдены в личном инвентаре';
            END IF;
        END $$;
    """)
    op.execute("""
        UPDATE "WarehouseDB" AS warehouse SET quest_points = totals.quantity
        FROM (
            SELECT inventory.warehouse_id, SUM(item.quantity) AS quantity
            FROM "InventoryDB" AS inventory
            JOIN "ItemDB" AS item ON item.inventory_id = inventory.id
            JOIN "ItemSketchDB" AS sketch ON sketch.id = item.sketch_id
            WHERE sketch.tag = 'organ_point'
            GROUP BY inventory.warehouse_id
        ) AS totals WHERE totals.warehouse_id = warehouse.id
    """)
    op.execute("""DELETE FROM "ItemDB" WHERE sketch_id = (SELECT id FROM "ItemSketchDB" WHERE tag = 'organ_point')""")
    op.execute("""DELETE FROM "ItemSketchDB" WHERE tag = 'organ_point'""")
