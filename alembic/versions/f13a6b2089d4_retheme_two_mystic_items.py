"""Change the appearance of two buff items without changing their effects."""

import sqlalchemy as sa
from alembic import op

revision = 'f13a6b2089d4'
down_revision = 'a6c9e715b324'
branch_labels = None
depends_on = None

ITEMS = (
    ('night_watch_coffee', ('Кофе ночного дозора', '☕', 'Выпить кофе'),
     ('Настой бодрствующего духа', '🧪', 'Выпить настой')),
    ('detective_monocle', ('Монокль за гранью завесы', '🔍', 'Использовать монокль'),
     ('Перо провидца', '🪶', 'Использовать перо')),
)


def retheme(version):
    items = sa.table('ItemSketchDB', sa.column('tag', sa.String), sa.column('name', sa.String),
                     sa.column('emodzi', sa.String), sa.column('actions', sa.JSON))
    connection = op.get_bind()
    for tag, old, new in ITEMS:
        target = (old, new)[version]
        actions = connection.execute(sa.select(items.c.actions).where(items.c.tag == tag)).scalar_one_or_none()
        if actions is None:
            continue
        actions = dict(actions)
        if isinstance(actions.get('grant_buff'), dict):
            actions['grant_buff'] = dict(actions['grant_buff'], button_text=target[2], button_emoji=target[1])
        connection.execute(items.update().where(items.c.tag == tag).values(
            name=target[0], emodzi=target[1], actions=actions,
        ))


def upgrade():
    retheme(1)


def downgrade():
    retheme(0)
