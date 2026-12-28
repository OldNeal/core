"""Weekly prizes for the existing leaderboards.

The rankings are evaluated at payout time; they cannot reconstruct a missed
week's historical balances or membership. PostgreSQL owns payout idempotency.
"""
from datetime import datetime, timedelta
from typing import get_args

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy import JSON, Column, Date, MetaData, Table

from app.db.base import async_session_maker
from app.db.dao.models import DAO
from app.db.models.organ import DEFAULT_WAREHOUSE_NAME, OrganDB
from app.db.models.player import PlayerDB
from app.db.models.question import EruditeDB, QuestionDB
from app.logic.achievement import AchievementLogic
from app.logic.buff import BuffEngine
from app.logic.organ_quest import MOSCOW, OrganQuestLogic, current_week
from app.logic.stats import _utc_midnight
from app.validate.api.buff import BuffGrantInput
from app.validate.api.stats import LeaderboardKind


payouts = Table('WeeklyLeaderboardPayout', MetaData(),
                Column('week_start', Date, primary_key=True), Column('results', JSON))

# Activity/organization points are existing inventory items. Buffs last a week.
PERSONAL_ITEMS = (1500, 1000, 500)
ORGAN_ITEMS = (15, 10, 5)
PERSONAL_BUFF = (15, 10, 5)
ORGAN_BUFF = (6, 4, 2)
MESSAGE_BUFF = (5, 3, 2)
VOICE_BUFF = (3, 2, 1)
ORGAN_MESSAGE_BUFF = (3, 2, 1)
ORGAN_VOICE_BUFF = (2, 1, 1)
MAX_REWARDED_BOARDS = 3


def limit_winners(winners):
    """Keep the best three distinct boards per recipient and recipient type."""
    order = {kind: index for index, kind in enumerate(get_args(LeaderboardKind))}
    winners = sorted(winners, key=lambda row: (row['position'], order[row['kind']], row['entity_id']))
    seen = set()
    counts = {}
    selected = []
    for row in winners:
        scope = 'organization' if row['kind'] in ('orgs', 'org_members') else 'personal'
        recipient = (scope, row['recipient'])
        board = (recipient, row['kind'])
        if board in seen or counts.get(recipient, 0) >= MAX_REWARDED_BOARDS:
            continue
        selected.append(row)
        seen.add(board)
        counts[recipient] = counts.get(recipient, 0) + 1
    return selected


def score_query(dao, kind, start, end):
    if kind == 'orgs':
        return dao.organ_activity(start, end - timedelta(days=1))
    if kind == 'org_members':
        return dao.organ_members()
    if kind == 'streak':
        return dao.activity_streaks(datetime.now(MOSCOW).date())
    if kind == 'authors':
        return dao.question_authors(_utc_midnight(start), _utc_midnight(end))
    if kind == 'questions':
        return dao.hardest_questions()
    if kind == 'activity_points':
        return dao.activity_point_balances()
    if kind == 'quiz_rating':
        return dao.player_ratings()
    return dao.metric_scores(kind)


async def award_week(session, start):
    """Capture rankings before awarding anything, then commit as one unit."""
    await session.execute(text("SELECT pg_advisory_xact_lock(hashtext('weekly-leaderboard-payout'))"))
    exists = await session.scalar(select(payouts.c.week_start).where(payouts.c.week_start == start))
    if exists is not None:
        return False
    dao = DAO(session)
    end = start + timedelta(days=7)
    winners = []
    for kind in get_args(LeaderboardKind):
        rows = await dao.leaderboard.ranked_rows(score_query(dao.leaderboard, kind, start, end), None)
        for row in rows[:3]:
            recipient = row.entity_id
            if kind == 'questions':
                recipient = await session.scalar(
                    select(PlayerDB.user_id).select_from(QuestionDB)
                    .join(EruditeDB, EruditeDB.id == QuestionDB.author_id)
                    .join(PlayerDB, PlayerDB.id == EruditeDB.player_id)
                    .where(QuestionDB.id == row.entity_id)
                )
            if recipient is not None:
                winners.append({'kind': kind, 'entity_id': row.entity_id, 'recipient': recipient,
                                'position': row.position, 'rank': row.rank, 'score': float(row.score)})

    winners = limit_winners(winners)
    # This row and the inventory/effect changes commit or roll back together.
    await session.execute(insert(payouts).values(week_start=start, results=winners))
    achievements, quests, buffs = AchievementLogic(session), OrganQuestLogic(session), BuffEngine(session)
    for winner in winners:
        kind, recipient, position = winner['kind'], winner['recipient'], winner['position']
        index = position - 1
        organization = kind in ('orgs', 'org_members')
        if organization:
            organ = await session.get(OrganDB, recipient)
            warehouse = await quests._warehouse(organ)
            if warehouse is None:
                warehouse = await dao.warehouse.add({'organ_id': recipient, 'name': DEFAULT_WAREHOUSE_NAME})
            await quests._award_item(warehouse.id, ORGAN_ITEMS[index])
        else:
            await achievements.lock_user(recipient)
            await achievements.grant_resource_reward(recipient, 'activity_point', PERSONAL_ITEMS[index])
        await buffs.grant(BuffGrantInput(
            definition='organ_answer_reward' if organization else 'answer_reward',
            scope='organization' if organization else 'personal', target_id=recipient,
            source=f'weekly-leaderboard:{start}:{kind}:{winner["entity_id"]}',
            magnitude=ORGAN_BUFF[index] if organization else PERSONAL_BUFF[index],
            duration_seconds=7 * 24 * 60 * 60,
        ))
        definitions = (('organ_message_reward', 'organ_voice_reward') if organization
                       else ('message_reward', 'voice_reward'))
        magnitudes = ((ORGAN_MESSAGE_BUFF[index], ORGAN_VOICE_BUFF[index]) if organization
                      else (MESSAGE_BUFF[index], VOICE_BUFF[index]))
        for definition, magnitude in zip(definitions, magnitudes):
            await buffs.grant(BuffGrantInput(
                definition=definition,
                scope='organization' if organization else 'personal', target_id=recipient,
                source=f'weekly-leaderboard:{start}:{kind}:{winner["entity_id"]}',
                magnitude=magnitude, duration_seconds=7 * 24 * 60 * 60,
            ))
    return True


async def pay_last_week():
    # Redis coordinates workers; the database lock and payout row remain authoritative
    # if a Redis lease expires while a transaction is running.
    from app.redis.base import redis_client

    lock = redis_client.lock('weekly-leaderboard:payout', timeout=300, blocking=False)
    if not await lock.acquire():
        return
    try:
        async with async_session_maker() as session:
            async with session.begin():
                await award_week(session, current_week() - timedelta(days=7))
    finally:
        from redis.exceptions import LockError
        try:
            await lock.release()
        except LockError:
            pass
