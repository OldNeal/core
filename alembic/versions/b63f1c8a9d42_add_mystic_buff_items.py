"""Add items granting activity and quiz effects."""

import sqlalchemy as sa
from alembic import op

revision = 'b63f1c8a9d42'
down_revision = 'd14f9a127bca'
branch_labels = None
depends_on = None


def upgrade():
    table = sa.table(
        'ItemSketchDB', sa.column('name', sa.String), sa.column('tag', sa.String),
        sa.column('hash', sa.String), sa.column('description', sa.String),
        sa.column('emodzi', sa.String), sa.column('data', sa.JSON),
        sa.column('actions', sa.JSON),
    )
    op.bulk_insert(table, [
        {
            'name': 'Кофе Бессонного стража', 'tag': 'night_watch_coffee',
            'hash': 'a2a7128b3a5f4adeb3bd287f517c27f0', 'emodzi': '☕',
            'description': 'На час даёт 1 дополнительное очко активности за сообщение.',
            'data': {}, 'actions': {'grant_buff': {
                'button_text': 'Выпить кофе', 'button_emoji': '☕',
                'definition': 'message_reward', 'magnitude': 1, 'duration_seconds': 3600,
            }},
        },
        {
            'name': 'Монокль проницательного сыщика', 'tag': 'detective_monocle',
            'hash': '55df53c09b9a424ea244d1cb00f5709c', 'emodzi': '🔍',
            'description': 'Даёт 15 дополнительных очков за следующий правильный ответ.',
            'data': {}, 'actions': {'grant_buff': {
                'button_text': 'Использовать монокль', 'button_emoji': '🔍',
                'definition': 'answer_reward', 'magnitude': 15, 'uses': 1,
            }},
        },
    ])


def downgrade():
    connection = op.get_bind()
    tags = ('night_watch_coffee', 'detective_monocle')
    statement = sa.text('DELETE FROM "ItemDB" WHERE sketch_id IN '
                        '(SELECT id FROM "ItemSketchDB" WHERE tag IN :tags)').bindparams(
                            sa.bindparam('tags', expanding=True))
    connection.execute(statement, {'tags': tags})
    statement = sa.text('DELETE FROM "ItemSketchDB" WHERE tag IN :tags').bindparams(
        sa.bindparam('tags', expanding=True))
    connection.execute(statement, {'tags': tags})
