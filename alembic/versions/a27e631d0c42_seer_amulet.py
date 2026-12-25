"""Rename the seer's item and update its button."""

import sqlalchemy as sa
from alembic import op

revision = 'a27e631d0c42'
down_revision = 'f13a6b2089d4'
branch_labels = None
depends_on = None


def update_item(name, emoji, button):
    items = sa.table('ItemSketchDB', sa.column('tag', sa.String), sa.column('name', sa.String),
                     sa.column('emodzi', sa.String), sa.column('actions', sa.JSON))
    connection = op.get_bind()
    actions = connection.execute(sa.select(items.c.actions).where(items.c.tag == 'detective_monocle')).scalar_one_or_none()
    if actions is None:
        return
    actions = dict(actions)
    if isinstance(actions.get('grant_buff'), dict):
        actions['grant_buff'] = dict(actions['grant_buff'], button_text=button, button_emoji=emoji)
    connection.execute(items.update().where(items.c.tag == 'detective_monocle').values(
        name=name, emodzi=emoji, actions=actions,
    ))


def upgrade():
    update_item('Печать провидца', '🪬', 'Активировать печать')


def downgrade():
    update_item('Перо провидца', '🪶', 'Использовать перо')
