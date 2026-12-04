from app.db.decor import DAO, get_dao
from app.redis.base import BaseHashs, BaseStore


class ChatHashs(BaseHashs):
    TG_HASH = 'telegram_chat_id'
    GENERAL_HASH = 'general_chat_id'
    DS_HASH = 'discord_server_id'


class ChatStore(BaseStore):
    hashs_cls = ChatHashs
    hashs: type[ChatHashs]

    async def cache_chat(self, chat_id: int, tg_id: int | None) -> None:
        if tg_id is None:
            return
        async with self.client.pipeline(transaction=True) as pipe:
            pipe.hset(self.hashs.TG_HASH, tg_id, chat_id)
            pipe.hset(self.hashs.GENERAL_HASH, chat_id, tg_id)
            await pipe.execute()

    async def delete_chat(self, chat_id: int, tg_id: int | None) -> None:
        if tg_id is None:
            await self.client.hdel(self.hashs.GENERAL_HASH, chat_id)
            return
        # A concurrent registration may already have cached a new chat ID.
        await self.client.eval(
            """
            redis.call('HDEL', KEYS[1], ARGV[1])
            if redis.call('HGET', KEYS[2], ARGV[2]) == ARGV[1] then
                redis.call('HDEL', KEYS[2], ARGV[2])
            end
            """,
            2, self.hashs.GENERAL_HASH, self.hashs.TG_HASH, chat_id, tg_id,
        )

    @get_dao(commit=False)
    async def cache_all(self, dao: DAO) -> None:
        telegram_ids = dict(await dao.chat.list_telegram_ids())
        discord_ids = dict(await dao.ds_server.list_discord_ids())
        if not telegram_ids and not discord_ids:
            return
        async with self.client.pipeline(transaction=True) as pipe:
            if telegram_ids:
                pipe.hset(self.hashs.TG_HASH, mapping={tg_id: chat_id for chat_id, tg_id in telegram_ids.items()})
            if discord_ids:
                pipe.hset(self.hashs.DS_HASH, mapping={ds_id: server_id for server_id, ds_id in discord_ids.items()})
            pipe.hset(
                self.hashs.GENERAL_HASH,
                mapping=telegram_ids | {
                    self.hashs.discord_field(server_id): ds_id for server_id, ds_id in discord_ids.items()
                },
            )
            await pipe.execute()

    async def get_chat_id(self, tg_id: int) -> int | None:
        value = await self.client.hget(self.hashs.TG_HASH, tg_id)
        return int(value) if value is not None else None

    async def get_tg_id(self, chat_id: int) -> int | None:
        value = await self.client.hget(self.hashs.GENERAL_HASH, chat_id)
        return int(value) if value is not None else None

    async def cache_discord_server(self, server_id: int, ds_id: int) -> None:
        async with self.client.pipeline(transaction=True) as pipe:
            pipe.hset(self.hashs.DS_HASH, ds_id, server_id)
            pipe.hset(self.hashs.GENERAL_HASH, self.hashs.discord_field(server_id), ds_id)
            await pipe.execute()

    async def get_server_id_by_ds_id(self, ds_id: int) -> int | None:
        value = await self.client.hget(self.hashs.DS_HASH, ds_id)
        return int(value) if value is not None else None

    async def get_ds_id(self, server_id: int) -> int | None:
        value = await self.client.hget(self.hashs.GENERAL_HASH, self.hashs.discord_field(server_id))
        return int(value) if value is not None else None
