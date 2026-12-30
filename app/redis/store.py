from redis.asyncio import Redis
from app.redis.base import redis_client, redis_ping
from app.redis.user import UserStore
from app.redis.game import GameStore
from app.redis.activity import ActivityStore
from app.redis.shop import ShopStore
from app.redis.achievement import AchievementStore
from app.redis.chat import ChatStore
from app.redis.question import QuestionStore
from app.redis.message import MessageStore
from app.redis.account_link import AccountLinkStore
from app.redis.organ import OrganApplicationStore, OrganInvitationStore
from app.redis.llm_quota import LLMQuotaStore

class Store:
    def __init__(self, client: Redis = redis_client, **kwargs):
        self.client = client
        self.kwargs = kwargs

        self.user = UserStore(client, **kwargs)
        self.game = GameStore(client, **kwargs)
        self.chat = ChatStore(client, **kwargs)
        self.activity = ActivityStore(client, **kwargs)
        self.shop = ShopStore(client, **kwargs)
        self.achievement = AchievementStore(client, **kwargs)
        self.question = QuestionStore(client, **kwargs)
        self.llm_quota = LLMQuotaStore(client, **kwargs)
        self.message = MessageStore(client, **kwargs)
        self.account_link = AccountLinkStore(client, **kwargs)
        self.organ_invitation = OrganInvitationStore(client, **kwargs)
        self.organ_application = OrganApplicationStore(client, **kwargs)

    @classmethod
    async def start(self):
        await self.ping()
        await ChatStore(redis_client).cache_all()
        return await UserStore(redis_client).start()

    @classmethod
    async def ping(self):
        return await redis_ping(True)

    async def close(self):
        return await self.client.aclose()

store = Store()
