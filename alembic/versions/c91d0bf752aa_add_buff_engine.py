from alembic import op
import sqlalchemy as sa

revision = 'c91d0bf752aa'
down_revision = '8bb3ad91fc32'
branch_labels = None
depends_on = None


def upgrade():
    common = lambda: [sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.func.now(), nullable=False)]
    op.create_table('BuffGrantDB', *common(),
        sa.Column('definition', sa.String(100), nullable=False),
        sa.Column('scope', sa.String(20), nullable=False), sa.Column('target_id', sa.Integer()),
        sa.Column('source', sa.String(200), nullable=False), sa.Column('magnitude', sa.Float(), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True)), sa.Column('remaining_uses', sa.Integer()),
        sa.Column('revoked_at', sa.DateTime(timezone=True)), sa.Column('actor_id', sa.Integer()))
    op.create_index('ix_BuffGrantDB_definition', 'BuffGrantDB', ['definition'])
    op.create_index('ix_buff_scope_target', 'BuffGrantDB', ['scope', 'target_id'])
    op.create_table('BuffActionDB', *common(), sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('action_id', sa.String(200), nullable=False), sa.Column('action', sa.String(100), nullable=False),
        sa.Column('request', sa.JSON(), nullable=False), sa.Column('result', sa.JSON(), nullable=False),
        sa.UniqueConstraint('user_id', 'action_id', name='uq_buff_action_user_key'))


def downgrade():
    op.drop_table('BuffActionDB')
    op.drop_table('BuffGrantDB')
