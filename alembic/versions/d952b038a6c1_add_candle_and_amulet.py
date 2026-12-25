"""Add meditation and madness protection items."""

import sqlalchemy as sa
from alembic import op

revision = 'd952b038a6c1'
down_revision = 'b63f1c8a9d42'
branch_labels = None
depends_on = None


def upgrade():
    table = sa.table(
        'ItemSketchDB', sa.column('name', sa.String), sa.column('tag', sa.String),
        sa.column('hash', sa.String), sa.column('description', sa.String),
        sa.column('emodzi', sa.String), sa.column('data', sa.JSON), sa.column('actions', sa.JSON),
    )
    op.bulk_insert(table, [
        {'name': 'Свеча под покровом ночи', 'tag': 'night_candle',
         'hash': '410a871361f94817b89e8d4a9fb0b126', 'emodzi': '🕯️', 'data': {},
         'description': 'Следующая медитация снимает на 1 очко безумия больше.',
         'actions': {'grant_buff': {'button_text': 'Зажечь свечу', 'button_emoji': '🕯️',
                                    'definition': 'night_candle_calm', 'uses': 1}}},
        {'name': 'Амулет ясного разума', 'tag': 'clear_mind_amulet',
         'hash': '031941cc15bc44c7b26cb600ca0bfcd8', 'emodzi': '🧿', 'data': {},
         'description': 'На неделю снижает ежедневный прирост безумия на 20%.',
         'actions': {'grant_buff': {'button_text': 'Использовать амулет', 'button_emoji': '🧿',
                                    'definition': 'clear_mind_amulet', 'duration_seconds': 604800}}},
    ])


def downgrade():
    connection = op.get_bind()
    tags = ('night_candle', 'clear_mind_amulet')
    for sql in ('DELETE FROM "ItemDB" WHERE sketch_id IN (SELECT id FROM "ItemSketchDB" WHERE tag IN :tags)',
                'DELETE FROM "ItemSketchDB" WHERE tag IN :tags'):
        connection.execute(sa.text(sql).bindparams(sa.bindparam('tags', expanding=True)), {'tags': tags})
