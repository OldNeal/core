"""Добавить билет на один дополнительный ответ ИИ."""
import json
import sqlalchemy as sa
from alembic import op

revision = 'b798dc3eb64a'
down_revision = 'f431ac87b209'
branch_labels = None
depends_on = None

DESCRIPTION = 'Добавляет один ответ ИИ на текущий день; лимит обновляется в полночь по Москве.'


def upgrade():
    op.execute(sa.text("""
        INSERT INTO "ItemSketchDB" (name, tag, hash, description, emodzi, data, actions)
        VALUES ('Кусочек Арродеса', 'llm_ticket', 'b798dc3eb64a4c218f9a64117d57d588',
                :description, '🪞', '{}', CAST(:actions AS json))
    """).bindparams(
        sa.bindparam('description', DESCRIPTION, type_=sa.String()),
        sa.bindparam('actions', json.dumps({
            'restore_llm_limit': {
                'button_text': 'Использовать кусочек', 'button_emoji': '🪞',
                'description': DESCRIPTION, 'arguments': {},
            },
        }, ensure_ascii=False), type_=sa.String()),
    ))


def downgrade():
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM "ItemDB" WHERE sketch_id IN
                (SELECT id FROM "ItemSketchDB" WHERE tag = 'llm_ticket')) OR EXISTS
                (SELECT 1 FROM "PromoCodeItemDB" WHERE sketch_id IN
                (SELECT id FROM "ItemSketchDB" WHERE tag = 'llm_ticket')) THEN
                RAISE EXCEPTION 'Кусочек Арродеса используются, откат невозможен';
            END IF;
        END $$;
    """)
    op.execute("""DELETE FROM "ItemSketchDB" WHERE tag = 'llm_ticket'""")
