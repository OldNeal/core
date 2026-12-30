from time import time

from app.redis.base import BaseStore


class GameStore(BaseStore):
    async def heartbeat(self) -> int | None:
        previous = await self.client.set('games:heartbeat', int(time()), get=True)
        return int(previous) if previous is not None else None
