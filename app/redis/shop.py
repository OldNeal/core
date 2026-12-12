from dataclasses import dataclass

from redis.exceptions import RedisError

from app.exception.shop import ShopUnavailable
from app.redis.base import BaseHashs, BaseStore


class ShopHashs(BaseHashs):
    @staticmethod
    def stock(code: str) -> str:
        return f'shop:{{{code}}}:stock'

    @staticmethod
    def user(code: str, user_id: int) -> str:
        return f'shop:{{{code}}}:user:{user_id}'

    @classmethod
    def period(cls, code: str, user_id: int, period: str, expiry: int | None = None) -> str:
        key = f'{cls.user(code, user_id)}:{period}'
        return f'{key}:{expiry}' if expiry is not None else key


@dataclass(frozen=True)
class ShopCounter:
    name: str
    key: str
    limit: int | None
    expires_at: int = 0
    seconds: int = 0


# Check the entire basket of limits before changing any counter.
RESERVE = """
local quantity = tonumber(ARGV[1])
local now = tonumber(redis.call('TIME')[1])
local expiries = {}
for i, key in ipairs(KEYS) do
    local offset = (i - 1) * 3 + 2
    local limit = tonumber(ARGV[offset])
    local expiry = tonumber(ARGV[offset + 1])
    local seconds = tonumber(ARGV[offset + 2])
    local recorded = redis.call('GET', key)
    local count = 0
    if recorded then
        local stored_count, stored_expiry = string.match(recorded, '^(%d+):(%d+)$')
        count = tonumber(stored_count)
        expiry = tonumber(stored_expiry)
    elseif seconds > 0 then
        expiry = now + seconds
    end
    if expiry > 0 and expiry <= now then return { -i } end
    if limit >= 0 and count + quantity > limit then return { -i } end
    expiries[i] = expiry
end
for i, key in ipairs(KEYS) do
    local recorded = redis.call('GET', key)
    local count = recorded and tonumber(string.match(recorded, '^%d+')) or 0
    redis.call('SET', key, (count + quantity) .. ':' .. expiries[i])
    if expiries[i] > 0 then redis.call('EXPIREAT', key, expiries[i]) end
end
return expiries
"""

RELEASE = """
local quantity = tonumber(ARGV[1])
for i, key in ipairs(KEYS) do
    local recorded = redis.call('GET', key)
    if recorded then
        local count, expiry = string.match(recorded, '^(%d+):(%d+)$')
        if tonumber(expiry) == tonumber(ARGV[i + 1]) then
            local remaining = tonumber(count) - quantity
            if remaining <= 0 then
                redis.call('DEL', key)
            else
                redis.call('SET', key, remaining .. ':' .. expiry)
                if tonumber(expiry) > 0 then redis.call('EXPIREAT', key, expiry) end
            end
        end
    end
end
"""


class ShopStore(BaseStore):
    hashs_cls = ShopHashs
    hashs: type[ShopHashs]

    async def read(self, counters: list[ShopCounter]):
        if not counters:
            return []
        try:
            values = await self.client.mget([counter.key for counter in counters])
            return [tuple(map(int, value.split(':'))) if value else (0, 0) for value in values]
        except (RedisError, ValueError) as exc:
            raise ShopUnavailable() from exc

    async def reserve(self, counters: list[ShopCounter], quantity: int):
        keys = [counter.key for counter in counters]
        args = [
            value
            for counter in counters
            for value in (
                -1 if counter.limit is None else counter.limit, counter.expires_at, counter.seconds,
            )
        ]
        try:
            return await self.client.eval(RESERVE, len(keys), *keys, quantity, *args)
        except RedisError as exc:
            raise ShopUnavailable() from exc

    async def release(self, counters: list[ShopCounter], quantity: int, expiries: list[int]):
        await self.client.eval(
            RELEASE, len(counters), *(counter.key for counter in counters), quantity, *expiries,
        )
