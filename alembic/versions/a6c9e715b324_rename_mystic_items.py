"""Rename three mystical items."""

import sqlalchemy as sa
from alembic import op

revision = 'a6c9e715b324'
down_revision = 'd952b038a6c1'
branch_labels = None
depends_on = None

NAMES = (
    ('night_watch_coffee', 'Кофе Бессонного стража', 'Кофе ночного дозора'),
    ('detective_monocle', 'Монокль проницательного сыщика', 'Монокль за гранью завесы'),
    ('night_candle', 'Свеча под покровом ночи', 'Свеча вечной ночи'),
)


def rename(old_index, new_index):
    connection = op.get_bind()
    query = sa.text('UPDATE "ItemSketchDB" SET name = :new_name WHERE tag = :tag AND name = :old_name')
    for row in NAMES:
        connection.execute(query, {'tag': row[0], 'old_name': row[old_index], 'new_name': row[new_index]})


def upgrade():
    rename(1, 2)


def downgrade():
    rename(2, 1)
