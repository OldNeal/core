"""Суточные лимиты ответов модели и дополнительные ответы."""
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from uuid import uuid4

from app.redis.base import BaseStore

MOSCOW_TZ = timezone(timedelta(hours=3))
DAILY_LLM_LIMIT = 3


def current_window(now=None):
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError('now must include a timezone')
    local = now.astimezone(MOSCOW_TZ)
    end = datetime.combine(local.date() + timedelta(days=1), time.min, tzinfo=MOSCOW_TZ)
    return local.strftime('%Y%m%d'), int(end.timestamp())


@dataclass(frozen=True)
class Reservation:
    count_key: str
    token_key: str


class LLMQuotaStore(BaseStore):
    RESERVE = """
local count = tonumber(redis.call('GET', KEYS[1]) or '0')
local bonus = tonumber(redis.call('GET', KEYS[2]) or '0')
if count >= tonumber(ARGV[1]) + bonus then return 0 end
redis.call('INCR', KEYS[1])
redis.call('EXPIREAT', KEYS[1], ARGV[2])
redis.call('SET', KEYS[3], '1')
redis.call('EXPIREAT', KEYS[3], ARGV[2])
return 1
"""
    RELEASE = """
if redis.call('DEL', KEYS[2]) == 0 then return 0 end
if tonumber(redis.call('GET', KEYS[1]) or '0') > 0 then redis.call('DECR', KEYS[1]) end
return 1
"""
    BONUS = """
local total = redis.call('INCRBY', KEYS[1], ARGV[1])
redis.call('EXPIREAT', KEYS[1], ARGV[2])
return total
"""
    REVERSE_BONUS = """
local count = tonumber(redis.call('GET', KEYS[1]) or '0')
if count > 0 then redis.call('DECRBY', KEYS[1], math.min(count, tonumber(ARGV[1]))) end
return 1
"""

    async def get_limit(self, user_id, *, now=None):
        now = now or datetime.now(timezone.utc)
        day, end = current_window(now)
        base = f'llm:daily:{day}:user:{user_id}'
        used, bonus = await self.client.mget(base + ':used', base + ':bonus')
        return int(used or 0), int(bonus or 0), max(0, end - int(now.timestamp()))

    async def reserve(self, user_id, *, now=None):
        day, end = current_window(now)
        base = f'llm:daily:{day}:user:{user_id}'
        count, bonus, token = base + ':used', base + ':bonus', base + ':reservation:' + uuid4().hex
        ok = await self.client.eval(self.RESERVE, 3, count, bonus, token, DAILY_LLM_LIMIT, end)
        return Reservation(count, token) if ok else None

    async def release(self, reservation):
        await self.client.eval(self.RELEASE, 2, reservation.count_key, reservation.token_key)

    async def grant_bonus(self, user_id, quantity=1, *, now=None):
        day, end = current_window(now)
        key = f'llm:daily:{day}:user:{user_id}:bonus'
        await self.client.eval(self.BONUS, 1, key, quantity, end)
        return key

    async def reverse_bonus(self, key, quantity):
        await self.client.eval(self.REVERSE_BONUS, 1, key, quantity)
