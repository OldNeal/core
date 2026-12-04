from datetime import datetime, timedelta
from json import dumps
from uuid import UUID

from pydantic import BaseModel

from app.redis.base import BaseStore
from app.validate.api.account_link import AccountLinkPlatform, LinkStatus


class AccountLinkRequest(BaseModel):
    request_id: UUID
    telegram_user_id: int
    telegram_id: int
    discord_user_id: int
    discord_id: int
    former_telegram_id: int | None
    former_discord_id: int | None = None
    initiator_platform: AccountLinkPlatform = 'telegram'
    expires_at: datetime
    code_digest: str
    attempts: int = 0
    status: LinkStatus = 'delivering'

    @property
    def initiator_user_id(self) -> int:
        return self.telegram_user_id if self.initiator_platform == 'telegram' else self.discord_user_id

    @property
    def recipient_user_id(self) -> int:
        return self.discord_user_id if self.initiator_platform == 'telegram' else self.telegram_user_id


class AccountLinkStore(BaseStore):
    ttl = timedelta(minutes=10)

    @staticmethod
    def key(request_id: UUID) -> str:
        return f'account-link:request:{request_id}'

    @staticmethod
    def current_key(user_id: int) -> str:
        return f'account-link:current:{user_id}'

    async def current_request_id(self, user_id: int) -> UUID | None:
        value = await self.client.get(self.current_key(user_id))
        return UUID(value) if value else None

    async def allow_delivery(
        self, initiator_user_id: int, recipient_id: int, initiator_platform: AccountLinkPlatform,
    ) -> bool:
        recipient_key = str(recipient_id) if initiator_platform == 'telegram' else f'telegram:{recipient_id}'
        return bool(await self.client.eval(
            """
            if redis.call('EXISTS', KEYS[1], KEYS[2]) > 0 then return 0 end
            redis.call('SET', KEYS[1], '1', 'EX', 60)
            redis.call('SET', KEYS[2], '1', 'EX', 60)
            return 1
            """,
            2, f'account-link:sender:{initiator_user_id}', f'account-link:recipient:{recipient_key}',
        ))

    async def get(self, request_id: UUID) -> AccountLinkRequest | None:
        data = await self.client.get(self.key(request_id))
        return AccountLinkRequest.model_validate_json(data) if data else None

    async def create_with_delivery(
        self, request: AccountLinkRequest, code: str, telegram_username: str | None,
    ) -> bool:
        if request.initiator_platform == 'telegram':
            platform, field, recipient_id = 'discord', 'ds_id', request.discord_id
        else:
            platform, field, recipient_id = 'telegram', 'tg_id', request.telegram_id
        delivery_key = f'message:{platform}:notify:account-link:{request.request_id.hex}'
        delivery = dumps({
            'request_id': str(request.request_id),
            'initiator_platform': request.initiator_platform,
            'initiator_user_id': request.initiator_user_id,
            'recipient_user_id': request.recipient_user_id,
            'initiator_platform_id': request.telegram_id if platform == 'discord' else request.discord_id,
            'telegram_username': telegram_username,
            'code': code,
        })
        return bool(await self.client.eval(
            """
            for i = 3, 4 do
                local previous = redis.call('GET', KEYS[i])
                local data = previous and redis.call('GET', 'account-link:request:' .. previous)
                if data then
                    local status = cjson.decode(data).status
                    if status == 'pending' or status == 'delivering' or
                       status == 'discord_confirmed' or status == 'telegram_confirmed' then return 0 end
                end
            end
            if not redis.call('SET', KEYS[1], ARGV[1], 'NX', 'EXAT', ARGV[2]) then
                return 0
            end
            redis.call('HSET', KEYS[2], ARGV[3], ARGV[4], 'data', ARGV[5])
            redis.call('EXPIREAT', KEYS[2], ARGV[2])
            for i = 3, 4 do redis.call('SET', KEYS[i], ARGV[6], 'EXAT', ARGV[2]) end
            return 1
            """,
            4, self.key(request.request_id), delivery_key,
            self.current_key(request.telegram_user_id), self.current_key(request.discord_user_id),
            request.model_dump_json(),
            int(request.expires_at.timestamp()), field, recipient_id, delivery, str(request.request_id),
        ))

    async def save(self, request: AccountLinkRequest) -> bool:
        key = self.key(request.request_id)
        data = request.model_dump_json()
        return bool(await self.client.set(key, data, xx=True, keepttl=True))

    async def delete(self, request_id: UUID) -> None:
        await self.client.delete(self.key(request_id))

    def lock(self, request_id: UUID):
        return self.client.lock(f'{self.key(request_id)}:lock', timeout=60, blocking_timeout=2)
