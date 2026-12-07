import sqlalchemy as sa
from alembic import op


revision = '0f71dc804ab2'
down_revision = 'a6e20f49c13b'
branch_labels = None
depends_on = None


def _update_catalog(reverse: bool) -> None:
    sequence = sa.table(
        'SequenceDB',
        sa.column('name', sa.String),
        sa.column('number', sa.Integer),
        sa.column('path_id', sa.Integer),
    )
    god = sequence.alias('god')
    sequence_names = (
        ('Повешенный', 9, 'Проситель Cекретов', 'Проситель Секретов'),
        ('Мир', 6, 'Каппелан Добродетель', 'Капеллан Добродетели'),
        ('Первый Росток', 2, 'Освобождëнный', 'Освобождённый'),
    )
    demigod_names = ('Демург Легенд', 'Демиург Легенд')
    current_path_name = demigod_names[int(reverse)]
    for path_name, number, old_name, new_name in (
        *sequence_names,
        (current_path_name, 0, *demigod_names),
    ):
        source, target = (new_name, old_name) if reverse else (old_name, new_name)
        path_ids = sa.select(god.c.path_id).where(
            god.c.number == 0,
            god.c.name == path_name,
        )
        op.execute(
            sequence.update()
            .where(sequence.c.path_id.in_(path_ids), sequence.c.number == number, sequence.c.name == source)
            .values(name=target)
        )

    sketch = sa.table(
        'ItemSketchDB',
        sa.column('tag', sa.String),
        sa.column('description', sa.String),
        sa.column('actions', sa.dialects.postgresql.JSON),
    )
    actions = sketch.c.actions.cast(sa.dialects.postgresql.JSONB)
    action_description = ('restore_activity_limit', 'description')
    for tag, points in (('coffee', 100), ('apple', 50)):
        old_text = f'Восстанавливает до {points} очков лимита за сообщения.'
        new_text = f'Пополняет лимит начисления очков за сообщения (до {points} очков).'
        source, target = (new_text, old_text) if reverse else (old_text, new_text)
        op.execute(
            sketch.update()
            .where(sketch.c.tag == tag, sketch.c.description == source)
            .values(description=target)
        )
        op.execute(
            sketch.update()
            .where(sketch.c.tag == tag, actions[action_description].astext == source)
            .values(actions=sa.func.jsonb_set(
                actions,
                sa.dialects.postgresql.array(action_description, type_=sa.Text),
                sa.func.to_jsonb(sa.cast(target, sa.Text)),
                sa.false(),
            ).cast(sa.dialects.postgresql.JSON))
        )


def upgrade():
    _update_catalog(reverse=False)


def downgrade():
    _update_catalog(reverse=True)
