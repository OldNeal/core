from app.redis.base import BaseHashs, BaseStore


class SampleHashs(BaseHashs):
    NAMES = 'sample:names'


class SampleStore(BaseStore):
    hashs_cls = SampleHashs

    async def get_name(self, sample_id: int) -> str | None:
        return await self.client.hget(self.hashs.NAMES, sample_id)

    async def set_name(self, sample_id: int, name: str) -> None:
        await self.client.hset(self.hashs.NAMES, sample_id, name)

    async def delete_name(self, sample_id: int) -> None:
        await self.client.hdel(self.hashs.NAMES, sample_id)
