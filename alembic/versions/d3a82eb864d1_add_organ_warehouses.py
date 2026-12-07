import sqlalchemy as sa
from alembic import op


revision = 'd3a82eb864d1'
down_revision = '7ad31bf8e406'
branch_labels = None
depends_on = None


def timestamps():
    return (
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )


def upgrade():
    op.create_table(
        'WarehouseDB',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('organ_id', sa.Integer(), sa.ForeignKey('OrganDB.id', ondelete='CASCADE'), nullable=False),
        sa.Column('name', sa.String(50), nullable=False),
        *timestamps(),
    )
    op.create_index('ix_WarehouseDB_organ_id', 'WarehouseDB', ['organ_id'])
    op.create_table(
        'WarehouseAccessDB',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('warehouse_id', sa.Integer(), sa.ForeignKey('WarehouseDB.id', ondelete='CASCADE'), nullable=False),
        sa.Column('member_id', sa.Integer(), sa.ForeignKey('MemberDB.id', ondelete='CASCADE'), nullable=False),
        sa.Column('view', sa.Boolean(), nullable=True),
        sa.Column('deposit', sa.Boolean(), nullable=True),
        sa.Column('withdraw', sa.Boolean(), nullable=True),
        *timestamps(),
        sa.UniqueConstraint('warehouse_id', 'member_id', name='uq_warehouse_access_member'),
    )
    op.create_index('ix_WarehouseAccessDB_member_id', 'WarehouseAccessDB', ['member_id'])
    op.alter_column('InventoryDB', 'user_id', existing_type=sa.BigInteger(), nullable=True)
    op.add_column('InventoryDB', sa.Column('warehouse_id', sa.Integer(), nullable=True))
    op.create_unique_constraint('uq_inventory_warehouse', 'InventoryDB', ['warehouse_id'])
    op.create_foreign_key(
        'fk_inventory_warehouse', 'InventoryDB', 'WarehouseDB', ['warehouse_id'], ['id'], ondelete='CASCADE',
    )
    op.create_check_constraint(
        'ck_inventory_one_owner', 'InventoryDB', '(user_id IS NULL) <> (warehouse_id IS NULL)',
    )
    op.execute(sa.text(
        """INSERT INTO "WarehouseDB" (organ_id, name) SELECT id, 'Общий склад' FROM "OrganDB" """
    ))


def downgrade():
    op.execute(sa.text("""
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1
                FROM "ItemDB" AS item
                JOIN "InventoryDB" AS inventory ON inventory.id = item.inventory_id
                WHERE inventory.warehouse_id IS NOT NULL
            ) THEN
                RAISE EXCEPTION 'Empty all organization warehouses before downgrading';
            END IF;
        END;
        $$
    """))
    op.execute(sa.text('DELETE FROM "InventoryDB" WHERE warehouse_id IS NOT NULL'))
    op.drop_constraint('ck_inventory_one_owner', 'InventoryDB', type_='check')
    op.drop_constraint('fk_inventory_warehouse', 'InventoryDB', type_='foreignkey')
    op.drop_constraint('uq_inventory_warehouse', 'InventoryDB', type_='unique')
    op.drop_column('InventoryDB', 'warehouse_id')
    op.alter_column('InventoryDB', 'user_id', existing_type=sa.BigInteger(), nullable=False)
    op.drop_table('WarehouseAccessDB')
    op.drop_table('WarehouseDB')
