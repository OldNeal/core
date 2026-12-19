from app.exception.activity import ActivityPointLimitError
from app.redis.base import BaseHashs, BaseStore


GET_ACTIVITY_POINTS_LIMIT_MESSAGE = 1200


class ActivityHashs(BaseHashs):
    GET_POINTS = 'act:get-points:{user_id}'

    @classmethod
    def get_points(self, user_id: int):
        return self.GET_POINTS.format(user_id=user_id)


class ActivityStore(BaseStore):
    hashs_cls = ActivityHashs
    hashs: type[ActivityHashs]

    async def reset_activity_points_limit(self, user_id: int):
        key = self.hashs.get_points(user_id)
        async with self.client.pipeline() as pipe:
            pipe.delete(key)
            pipe.delete(self.hashs.limit_notified(key))
            results = await pipe.execute()
        return results[0]

    async def restore_activity_points_limit(self, user_id: int, points: int, quantity: int = 1) -> int:
        return await self.client.eval("""
            local used = tonumber(redis.call('GET', KEYS[1]) or '0')
            local capped = math.min(used, tonumber(ARGV[2]))
            if capped <= tonumber(ARGV[1]) * (tonumber(ARGV[3]) - 1) then return 0 end
            local restored = math.min(capped, tonumber(ARGV[1]) * tonumber(ARGV[3]))
            if restored > 0 then
                redis.call('SET', KEYS[1], capped - restored, 'XX', 'KEEPTTL')
                redis.call('DEL', KEYS[2])
            end
            return restored
        """, 2, self.hashs.get_points(user_id), self.hashs.limit_notified(self.hashs.get_points(user_id)),
            points, GET_ACTIVITY_POINTS_LIMIT_MESSAGE, quantity)

    async def reverse_activity_points_restore(self, user_id: int, points: int):
        await self.client.eval("""
            if redis.call('EXISTS', KEYS[1]) == 1 then
                redis.call('INCRBY', KEYS[1], ARGV[1])
            end
        """, 1, self.hashs.get_points(user_id), points)

    async def reset_all_activity_points_limits(self):
        deleted = 0
        keys = []
        async for key in self.client.scan_iter(match='act:get-points:*'):
            keys.append(key)
            if len(keys) >= 500:
                await self.client.delete(*[self.hashs.limit_notified(key) for key in keys])
                deleted += await self.client.delete(*keys)
                keys.clear()
        if keys:
            await self.client.delete(*[self.hashs.limit_notified(key) for key in keys])
            deleted += await self.client.delete(*keys)
        return deleted

    async def get_activity_points_limit(self, user_id: int):
        key = self.hashs.get_points(user_id)
        count = await self.client.get(key)
        ttl = await self.client.pttl(key)
        return int(count) if count else 0, max(0, ttl // 1000) if ttl >= 0 else 0

    async def check_activity_points(
        self,
        user_id: int,
        new_activity_points: int,
        activity_point_limit_ttl: int = 0,
        activity_points_limit: int = 0,
        *,
        allow_partial: bool = False,
    ) -> int:
        points = await self.client.eval(
            """
            local used = redis.call('GET', KEYS[1])
            local current = tonumber(used or '0')
            local remaining = tonumber(ARGV[3]) - current
            local points = tonumber(ARGV[1])
            if points > remaining then
                if ARGV[4] == '0' or remaining <= 0 then
                    return -1
                end
                points = remaining
            end
            redis.call('SET', KEYS[1], current + points, 'KEEPTTL')
            local ttl = tonumber(ARGV[2])
            if not used and ttl > 0 then
                redis.call('EXPIRE', KEYS[1], ttl)
            end
            return points
            """,
            1,
            self.hashs.get_points(user_id),
            new_activity_points,
            activity_point_limit_ttl,
            activity_points_limit,
            int(allow_partial),
        )
        if points == -1:
            raise ActivityPointLimitError()
        return points
