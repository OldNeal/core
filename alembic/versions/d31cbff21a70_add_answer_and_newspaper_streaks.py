import sqlalchemy as sa
from alembic import op


revision = 'd31cbff21a70'
down_revision = 'a640f2b187de'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('UserMetricsDB', sa.Column('answers_overall', sa.JSON(), server_default='{}', nullable=False))
    op.add_column('UserMetricsDB', sa.Column('newspaper_notifies', sa.BigInteger(), server_default='0', nullable=False))
    op.add_column('UserMetricsDB', sa.Column('last_newspaper_notify_day', sa.Date(), nullable=True))
    op.add_column('UserMetricsDB', sa.Column('newspaper_notify_streak_length', sa.Integer(), server_default='0', nullable=False))
    op.add_column('UserMetricsDB', sa.Column('longest_newspaper_notify_streak', sa.Integer(), server_default='0', nullable=False))

    # Each wrong answer starts another group. Correct answers in that group form a streak.
    op.execute("""
        WITH answers AS (
            SELECT metrics.user_id, answer.is_correct,
                   count(*) FILTER (WHERE NOT answer.is_correct) OVER (
                       PARTITION BY metrics.user_id
                       ORDER BY (result.achievement_difficulty IS NOT NULL), result.created_at, result.id
                   ) AS wrong_so_far
            FROM "UserMetricsDB" AS metrics
            JOIN "PlayerDB" AS player ON player.user_id = metrics.user_id
            JOIN "EruditeDB" AS erudite ON erudite.player_id = player.id
            JOIN "ResultsQuizDB" AS result ON result.erudite_id = erudite.id
            JOIN "AnswerQuizDB" AS answer ON answer.id = result.answer_id
            WHERE metrics.history_restored OR result.achievement_difficulty IS NOT NULL
        ),
        runs AS (
            SELECT user_id, wrong_so_far, count(*) AS total,
                   count(*) FILTER (WHERE is_correct) AS correct
            FROM answers
            GROUP BY user_id, wrong_so_far
        ),
        summaries AS (
            SELECT user_id, sum(total) AS total, sum(correct) AS correct,
                   max(correct) AS longest,
                   coalesce(max(correct) FILTER (WHERE wrong_so_far = 0), 0) AS leading,
                   (array_agg(correct ORDER BY wrong_so_far DESC))[1] AS current_streak
            FROM runs
            GROUP BY user_id
        )
        UPDATE "UserMetricsDB" AS metrics
        SET answers_overall = json_build_object(
            'total', summaries.total, 'correct', summaries.correct,
            'streak', summaries.current_streak, 'longest_streak', summaries.longest,
            'leading_streak', summaries.leading
        )
        FROM summaries
        WHERE summaries.user_id = metrics.user_id
    """)


def downgrade():
    op.drop_column('UserMetricsDB', 'longest_newspaper_notify_streak')
    op.drop_column('UserMetricsDB', 'newspaper_notify_streak_length')
    op.drop_column('UserMetricsDB', 'last_newspaper_notify_day')
    op.drop_column('UserMetricsDB', 'newspaper_notifies')
    op.drop_column('UserMetricsDB', 'answers_overall')
