from app.redis.base import BaseStore


class AchievementStore(BaseStore):
    async def history_restored(self, user_id: int) -> bool:
        return bool(await self.client.exists(f'achievement:history-restored:{user_id}'))

    async def mark_history_restored(self, user_id: int):
        await self.client.set(f'achievement:history-restored:{user_id}', '1')
