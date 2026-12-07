import sqlalchemy as sa
from alembic import op


revision = 'f2e5ad7dc041'
down_revision = 'd3a82eb864d1'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        'ItemSketchDB',
        sa.Column('actions', sa.JSON(), server_default=sa.text("'{}'"), nullable=False),
    )
    op.execute("""
        INSERT INTO "ItemSketchDB" (name, tag, hash, description, emodzi, data, actions)
        VALUES (
            'Письмо', 'letter', 'ac50f3de386a4bc38ad109c71583d2fb',
            'Письмо, которое можно отправить другому игроку.', '✉️',
            '{}', '{"send_notification": {}}'
        )
    """)


def downgrade():
    op.execute("""
        DELETE FROM "ItemDB"
        WHERE sketch_id IN (SELECT id FROM "ItemSketchDB" WHERE tag = 'letter')
    """)
    op.execute("""DELETE FROM "ItemSketchDB" WHERE tag = 'letter'""")
    op.drop_column('ItemSketchDB', 'actions')
