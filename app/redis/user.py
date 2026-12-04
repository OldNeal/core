from app.redis.base import BaseStore, BaseHashs
from app.db.decor import get_dao, DAO

class UserHashs(BaseHashs):
    TG_HASH = "telegram_id"
    GENERAL_HASH = "general_id"
    DS_HASH = 'discord_id'

class UserStore(BaseStore):
    hashs_cls = UserHashs
    hashs: type[UserHashs]
    
    def _cache_ids(self, pipe, user_id: int, tg_id: int | None, ds_id: int | None) -> None:
        if tg_id is not None:
            pipe.hset(self.hashs.TG_HASH, tg_id, user_id)
        if ds_id is not None:
            pipe.hset(self.hashs.DS_HASH, ds_id, user_id)
            pipe.hset(self.hashs.GENERAL_HASH, self.hashs.discord_field(user_id), ds_id)
        pipe.hset(self.hashs.GENERAL_HASH, user_id, f'{tg_id}:{ds_id}')

    async def cache_user(self, user_id: int, tg_id: int | None = None, ds_id: int | None = None):
        async with self.client.pipeline(transaction=True) as pipe:
            self._cache_ids(pipe, user_id, tg_id, ds_id)
            await pipe.execute()

    async def delete_user(self, user_id: int, tg_id: int | None = None):
        async with self.client.pipeline(transaction=True) as pipe:
            pipe.hdel(self.hashs_cls.GENERAL_HASH, user_id)
            if tg_id is not None:
                pipe.hdel(self.hashs_cls.TG_HASH, tg_id)
            await pipe.execute()

    async def transfer_account_cache(
        self, former_user_id: int, former_tg_id: int | None, former_ds_id: int | None,
        user_id: int, tg_id: int | None, ds_id: int | None,
    ) -> None:
        async with self.client.pipeline(transaction=True) as pipe:
            pipe.hdel(self.hashs.GENERAL_HASH, former_user_id, self.hashs.discord_field(former_user_id))
            for key, platform_id in ((self.hashs.TG_HASH, former_tg_id), (self.hashs.DS_HASH, former_ds_id)):
                if platform_id is None:
                    continue
                pipe.eval(
                    """
                    if redis.call('HGET', KEYS[1], ARGV[1]) == ARGV[2] then
                        redis.call('HDEL', KEYS[1], ARGV[1])
                    end
                    """,
                    1, key, platform_id, former_user_id,
                )
            self._cache_ids(pipe, user_id, tg_id, ds_id)
            await pipe.execute()

    @get_dao(commit=False)
    async def cache_all(self, dao: DAO):
        users = await dao.user.find_all()
        async with self.client.pipeline(transaction=True) as pipe:
            for user in users:
                self._cache_ids(pipe, user.id, user.tg_id, user.ds_id)
            await pipe.execute()

    async def delete_discord_user(self, user_id: int, ds_id: int) -> None:
        await self.client.eval(
            """
            redis.call('HDEL', KEYS[1], ARGV[1])
            if redis.call('HGET', KEYS[2], ARGV[2]) == ARGV[3] then
                redis.call('HDEL', KEYS[2], ARGV[2])
            end
            """,
            2, self.hashs.GENERAL_HASH, self.hashs.DS_HASH,
            self.hashs.discord_field(user_id), ds_id, user_id,
        )

    async def get_user_id_by_ds_id(self, ds_id: int) -> int | None:
        value = await self.client.hget(self.hashs.DS_HASH, ds_id)
        return int(value) if value is not None else None

    async def get_ds_id(self, user_id: int) -> int | None:
        _, _, ds_id = (await self.get_platform_ids(user_id)).partition(':')
        return int(ds_id) if ds_id != 'None' else None

    async def get_user_id(self, tg_id: int) -> int | None:
        v = await self.client.hget(self.hashs_cls.TG_HASH, tg_id)
        return int(v) if v else None
    
    async def get_tg_id(self, user_id: int) -> int | None:
        tg_id, _, _ = (await self.get_platform_ids(user_id)).partition(':')
        return int(tg_id) if tg_id != 'None' else None

    async def get_platform_ids(self, user_id: int) -> str:
        value = await self.client.hget(self.hashs.GENERAL_HASH, user_id)
        if value is not None and ':' in value:
            return value
        return f'{value}:None'

    async def hscan_all(self, key: str, batch: int = 1000):
        cursor = 0
        cursor, chunk = await self.client.hscan(key, cursor=cursor, count=batch)
        return chunk

    async def delete_all(self, key: str):
        return bool(await self.client.delete(key))

    async def start(self):
        await self.cache_all()
        return await self.hscan_all(self.hashs.TG_HASH)
