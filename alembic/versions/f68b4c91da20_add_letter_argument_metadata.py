from alembic import op


revision = 'f68b4c91da20'
down_revision = 'e41c63af72b0'
branch_labels = None
depends_on = None


ARGUMENT_METADATA = """
{
    "description": "Отправляет письмо выбранному игроку.",
    "arguments": {
        "purpose_user_id": {
            "name": "Получатель",
            "description": "Игрок, которому будет отправлено письмо.",
            "type": "user",
            "required": true,
            "location": "body"
        },
        "text": {
            "name": "Текст письма",
            "description": "Текст, который получит адресат.",
            "type": "string",
            "required": true,
            "min_length": 1,
            "max_length": 4000,
            "location": "arguments"
        }
    }
}
"""


def upgrade():
    op.execute(f"""
        UPDATE "ItemSketchDB"
        SET actions = CAST(jsonb_set(
            CAST(actions AS jsonb),
            '{{send_notification}}',
            (CAST(actions AS jsonb) -> 'send_notification')
                || CAST($metadata$ {ARGUMENT_METADATA} $metadata$ AS jsonb),
            false
        ) AS json)
        WHERE tag = 'letter'
          AND jsonb_typeof(CAST(actions AS jsonb) -> 'send_notification') = 'object'
    """)


def downgrade():
    op.execute("""
        UPDATE "ItemSketchDB"
        SET actions = CAST(
            CAST(actions AS jsonb) #- '{send_notification,arguments}'
                                   #- '{send_notification,description}'
            AS json
        )
        WHERE tag = 'letter'
    """)
