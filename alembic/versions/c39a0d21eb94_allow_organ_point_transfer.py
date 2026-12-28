"""Разрешить передачу очков организации между игроками."""

from alembic import op


revision = 'c39a0d21eb94'
down_revision = '1f925acb72e4'
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        UPDATE "ItemSketchDB"
        SET parameters = (parameters::jsonb - 'player_transfer_allowed')::json
        WHERE tag = 'organ_point'
    """)


def downgrade():
    op.execute("""
        UPDATE "ItemSketchDB"
        SET parameters = (parameters::jsonb || '{"player_transfer_allowed": false}'::jsonb)::json
        WHERE tag = 'organ_point'
    """)
