from alembic import op


revision = 'a6e20f49c13b'
down_revision = 'f68b4c91da20'
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        INSERT INTO "ItemSketchDB" (name, tag, hash, description, emodzi, data, actions)
        VALUES
            ('Кофе', 'coffee', '7b16d80db07b4f09b245c62f1ee2da', 'Восстанавливает до 100 очков лимита за сообщения.', '☕',
             '{}', '{"restore_activity_limit": {"button_text": "Выпить кофе","button_emoji": "☕","description": "Восстанавливает до 100 очков лимита за сообщения.","points": 100,"arguments": {}}}'),
            ('Яблоко', 'apple', 'db56f88a41c04f9fb4a159c73da4ae', 'Восстанавливает до 50 очков лимита за сообщения.', '🍎',
             '{}', '{"restore_activity_limit": {"button_text": "Съесть яблоко","button_emoji": "🍎","description": "Восстанавливает до 50 очков лимита за сообщения.","points": 50,"arguments": {}}}')
    """)


def downgrade():
    op.execute("""
        DELETE FROM "ItemDB"
        WHERE sketch_id IN (SELECT id FROM "ItemSketchDB" WHERE tag IN ('coffee', 'apple'))
    """)
    op.execute("""DELETE FROM "ItemSketchDB" WHERE tag IN ('coffee', 'apple')""")
