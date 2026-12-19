"""Add Glicko-2 ratings for quiz players and questions."""
import sqlalchemy as sa
from alembic import op

revision = 'c639ad10e21f'
down_revision = 'b78a13d952f0'
branch_labels = None
depends_on = None


def upgrade():
    for table in ('QuestionDB', 'EruditeDB'):
        op.add_column(table, sa.Column('rating', sa.Float(), server_default='1500', nullable=False))
        op.add_column(table, sa.Column('rating_deviation', sa.Float(), server_default='350', nullable=False))
        op.add_column(table, sa.Column('rating_volatility', sa.Float(), server_default='0.06', nullable=False))


def downgrade():
    for table in ('QuestionDB', 'EruditeDB'):
        for column in ('rating_volatility', 'rating_deviation', 'rating'):
            op.drop_column(table, column)
