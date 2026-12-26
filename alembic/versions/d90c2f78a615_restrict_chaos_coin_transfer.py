"""Запретить передачу монет Хаоса между игроками."""

from alembic import op

revision = 'd90c2f78a615'
down_revision = 'b72f6d43c901'
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        UPDATE "ItemSketchDB"
        SET parameters = (COALESCE(parameters::jsonb, '{}'::jsonb)
                          || '{"player_transfer_allowed": false}'::jsonb)::json
        WHERE tag = 'chaos_coin'
    """)


def downgrade():
    op.execute("""
        UPDATE "ItemSketchDB"
        SET parameters = (parameters::jsonb - 'player_transfer_allowed')::json
        WHERE tag = 'chaos_coin'
    """)
