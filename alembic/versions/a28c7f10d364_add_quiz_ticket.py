import json

import sqlalchemy as sa
from alembic import op


revision = 'a28c7f10d364'
down_revision = 'f19b30c7e2a4'
branch_labels = None
depends_on = None


DESCRIPTION = 'Восстанавливает одну потраченную попытку ответа на вопрос сегодня.'


def upgrade():
    op.execute(sa.text("""
        INSERT INTO "ItemSketchDB" (name, tag, hash, description, emodzi, data, actions)
        VALUES ('Билет викторины', 'quiz_ticket', 'ce240ad7fb244af5bc1e5b910579710c',
                :description, '🎟️', '{}', CAST(:actions AS json))
    """).bindparams(
        sa.bindparam('description', DESCRIPTION, type_=sa.String()),
        sa.bindparam('actions', json.dumps({
            'restore_question_limit': {
                'button_text': 'Использовать билет',
                'button_emoji': '🎟️',
                'description': DESCRIPTION,
                'arguments': {},
            },
        }, ensure_ascii=False), type_=sa.String()),
    ))


def downgrade():
    op.execute("""
        DELETE FROM "ItemDB"
        WHERE sketch_id IN (SELECT id FROM "ItemSketchDB" WHERE tag = 'quiz_ticket')
    """)
    op.execute("""DELETE FROM "ItemSketchDB" WHERE tag = 'quiz_ticket'""")
