"""Add organization reward items and clarity cooldown."""

import sqlalchemy as sa
from alembic import op

revision = 'b8a42d9c73e1'
down_revision = 'c39a0d21eb94'
branch_labels = None
depends_on = None

ITEMS = (
    ('Красноречие', 'organ_message_reward', 'b8a42d9c73e140009000000000000001', '+4 очка активности за сообщение на 24 часа. Действует на всю организацию. До 3 усилений одновременно.', '💬'),
    ('Голос сообщества', 'organ_voice_reward', 'b8a42d9c73e140009000000000000002', '+3 очка активности за минуту в голосовом канале на 24 часа. Действует на всю организацию. До 3 усилений одновременно.', '🎙️'),
    ('Хорошая память', 'organ_answer_reward', 'b8a42d9c73e140009000000000000003', '+12 очков активности за правильный ответ на 24 часа. Действует на всю организацию. До 3 усилений одновременно.', '📚'),
    ('Запас энергии', 'organ_activity_limit_boost', 'b8a42d9c73e140009000000000000004', '+120 к лимиту активности на 24 часа. Действует на всю организацию. До 3 усилений одновременно.', '⚡'),
    ('Дополнительное успокоение', 'organ_madness_calming_bonus', 'b8a42d9c73e140009000000000000005', '−1 безумия в день на 24 часа. Действует на всю организацию. До 3 усилений одновременно.', '🧘'),
    ('Настой ясности', 'clarity_potion', 'b8a42d9c73e140009000000000000006', 'Снимает до 5 очков безумия у вас. Можно использовать раз в 7 дней.', '🧪'),
)


def upgrade():
    op.add_column('UserDB', sa.Column('clarity_ready_at', sa.DateTime(timezone=True), nullable=True))
    items = sa.table('ItemSketchDB', sa.column('name', sa.String), sa.column('tag', sa.String),
                     sa.column('hash', sa.String), sa.column('description', sa.String),
                     sa.column('emodzi', sa.String), sa.column('data', sa.JSON))
    for name, tag, item_hash, description, emoji in ITEMS:
        op.execute(items.insert().values(
            name=name, tag=tag, hash=item_hash, description=description, emodzi=emoji,
            data=sa.literal_column("'{}'::json"),
        ))


def downgrade():
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM "ItemDB" WHERE sketch_id IN (
                    SELECT id FROM "ItemSketchDB" WHERE tag IN (
                        'organ_message_reward', 'organ_voice_reward', 'organ_answer_reward',
                        'organ_activity_limit_boost', 'organ_madness_calming_bonus', 'clarity_potion'
                    )
                )
            ) OR EXISTS (
                SELECT 1 FROM "PromoCodeItemDB" WHERE sketch_id IN (
                    SELECT id FROM "ItemSketchDB" WHERE tag IN (
                        'organ_message_reward', 'organ_voice_reward', 'organ_answer_reward',
                        'organ_activity_limit_boost', 'organ_madness_calming_bonus', 'clarity_potion'
                    )
                )
            ) THEN
                RAISE EXCEPTION 'Предметы используются, откат невозможен';
            END IF;
        END $$;
    """)
    op.execute("""DELETE FROM "ItemSketchDB" WHERE tag IN (
        'organ_message_reward', 'organ_voice_reward', 'organ_answer_reward',
        'organ_activity_limit_boost', 'organ_madness_calming_bonus', 'clarity_potion'
    )""")
    op.drop_column('UserDB', 'clarity_ready_at')
