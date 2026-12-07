from alembic import op


revision = 'e41c63af72b0'
down_revision = 'd8b721ae307c'
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        UPDATE "ItemSketchDB"
        SET actions = CAST(jsonb_set(
            CAST(actions AS jsonb),
            '{send_notification}',
            jsonb_build_object('button_text', 'Отправить письмо', 'button_emoji', '✉️'),
            false
        ) AS json)
        WHERE tag = 'letter'
          AND CAST(actions AS jsonb) -> 'send_notification' = CAST('{}' AS jsonb)
    """)


def downgrade():
    op.execute("""
        UPDATE "ItemSketchDB"
        SET actions = CAST(jsonb_set(
            CAST(actions AS jsonb), '{send_notification}', CAST('{}' AS jsonb), false
        ) AS json)
        WHERE tag = 'letter'
          AND CAST(actions AS jsonb) -> 'send_notification' =
              jsonb_build_object('button_text', 'Отправить письмо', 'button_emoji', '✉️')
    """)
