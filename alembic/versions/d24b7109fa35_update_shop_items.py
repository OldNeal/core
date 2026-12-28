"""Retire the infusion, rename organization items and enable multiple seer charges."""

from alembic import op
import sqlalchemy as sa

revision = 'd24b7109fa35'
down_revision = 'b8a42d9c73e1'
branch_labels = None
depends_on = None

NAMES = (
    ('organ_message_reward', 'Красноречие', 'Бонус организации за сообщения'),
    ('organ_voice_reward', 'Голос сообщества', 'Бонус организации за голосовой чат'),
    ('organ_answer_reward', 'Хорошая память', 'Бонус организации за правильные ответы'),
    ('organ_activity_limit_boost', 'Запас энергии', 'Повышение лимита активности организации'),
    ('organ_madness_calming_bonus', 'Дополнительное успокоение', 'Снижение безумия у участников организации'),
)


def update_items(reverse: bool):
    sketches = sa.table('ItemSketchDB', sa.column('tag', sa.String), sa.column('name', sa.String))
    for tag, old, new in NAMES:
        op.execute(sketches.update().where(sketches.c.tag == tag).values(name=old if reverse else new))

    before, after = ('seer_seal', 'answer_reward') if reverse else ('answer_reward', 'seer_seal')
    op.execute(f"""
        UPDATE "ItemSketchDB"
        SET actions = jsonb_set(actions::jsonb, '{{grant_buff,definition}}', '"{after}"')::json
        WHERE tag = 'detective_monocle' AND actions->'grant_buff'->>'definition' = '{before}'
    """)
    op.execute(f"""
        UPDATE "BuffGrantDB" AS grant_row
        SET definition = '{after}'
        FROM "ItemSketchDB" AS sketch
        WHERE sketch.tag = 'detective_monocle'
          AND grant_row.source = 'item:' || sketch.id
          AND grant_row.definition = '{before}'
    """)


def upgrade():
    update_items(False)
    for table in ('ItemDB', 'PromoCodeItemDB'):
        op.execute(f"""
            DELETE FROM "{table}"
            WHERE sketch_id IN (SELECT id FROM "ItemSketchDB" WHERE tag = 'night_watch_coffee')
        """)
    op.execute("""DELETE FROM "ItemSketchDB" WHERE tag = 'night_watch_coffee'""")


def downgrade():
    update_items(True)
    # Restore the catalog entry only. Deleted inventory and promo rewards cannot be recovered.
    op.execute("""
        INSERT INTO "ItemSketchDB" (name, tag, hash, description, emodzi, data, actions)
        VALUES ('Настой бодрствующего духа', 'night_watch_coffee', 'a2a7128b3a5f4adeb3bd287f517c27f0',
                'На час даёт 1 дополнительное очко активности за сообщение.', '🧪', '{}',
                '{"grant_buff":{"button_text":"Выпить настой","button_emoji":"🧪",
                "definition":"message_reward","magnitude":1,"duration_seconds":3600}}')
    """)
