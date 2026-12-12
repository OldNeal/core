from alembic import op


revision = 'f8c672a3de10'
down_revision = 'a28c7f10d364'
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        INSERT INTO "ItemSketchDB" (name, tag, hash, description, emodzi, data, actions)
        VALUES ('Монета Хаоса', 'chaos_coin', 'f8c672a3de10414d9a389b692367ce55',
                'Ценная монета за великие достижения.', '🪙', '{}', '{}')
    """)


def downgrade():
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM "ItemDB" WHERE sketch_id IN (
                    SELECT id FROM "ItemSketchDB" WHERE tag = 'chaos_coin'
                )
            ) OR EXISTS (
                SELECT 1 FROM "PromoCodeItemDB" WHERE sketch_id IN (
                    SELECT id FROM "ItemSketchDB" WHERE tag = 'chaos_coin'
                )
            ) THEN
                RAISE EXCEPTION 'Монеты Хаоса используются, откат невозможен';
            END IF;
        END $$;
    """)
    op.execute("""DELETE FROM "ItemSketchDB" WHERE tag = 'chaos_coin'""")
