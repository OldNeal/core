from alembic import op


revision = 'a6e9a1f2c4b8'
down_revision = '0f71dc804ab2'
branch_labels = None
depends_on = None

PROMPT = 'Отправьте текст, который получит адресат.'
TEXT_PATH = '{send_notification,arguments,text}'
PROMPT_PATH = '{send_notification,arguments,text,prompt}'


def upgrade():
    op.execute(f"""
        UPDATE "ItemSketchDB"
        SET actions = CAST(jsonb_set(
            CAST(actions AS jsonb), '{PROMPT_PATH}', to_jsonb(CAST('{PROMPT}' AS text))
        ) AS json)
        WHERE tag = 'letter'
          AND jsonb_typeof(CAST(actions AS jsonb) #> '{TEXT_PATH}') = 'object'
          AND CAST(actions AS jsonb) #> '{PROMPT_PATH}' IS NULL
    """)


def downgrade():
    op.execute(f"""
        UPDATE "ItemSketchDB"
        SET actions = CAST(CAST(actions AS jsonb) #- '{PROMPT_PATH}' AS json)
        WHERE tag = 'letter'
          AND CAST(actions AS jsonb) #>> '{PROMPT_PATH}' = '{PROMPT}'
    """)
