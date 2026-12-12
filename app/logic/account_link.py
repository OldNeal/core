from datetime import datetime, timezone
from hashlib import sha256
from hmac import compare_digest
from secrets import randbelow
from uuid import UUID, uuid4

from redis.exceptions import LockError
from app.db.models.main import DsUserDB
from app.exception.account_link import (
    AccountLinkAccountBannedError,
    AccountLinkAchievementDataError,
    AccountLinkAccountNotFoundError,
    AccountLinkAccountsChangedError,
    AccountLinkAlreadyLinkedError,
    AccountLinkAlreadyPendingError,
    AccountLinkBusyError,
    AccountLinkClosedError,
    AccountLinkCodeRequiredError,
    AccountLinkCodesBlockedError,
    AccountLinkConfirmationRequiredError,
    AccountLinkDiscordOwnerChangedError,
    AccountLinkExpiredError,
    AccountLinkInitiatorNotFoundError,
    AccountLinkInvalidCodeError,
    AccountLinkNotFoundError,
    AccountLinkNotReadyError,
    AccountLinkPlatformMissingError,
    AccountLinkRateLimitExceededError,
    AccountLinkRecipientChangedError,
    AccountLinkRecipientNotFoundError,
    AccountLinkUnexpectedCodeError,
)
from app.logic.base import BaseLogic
from app.redis.account_link import AccountLinkRequest
from app.validate.api.account_link import AccountLinkPlatform, AccountLinkResponse, CurrentAccountLink


class AccountLinkLogic(BaseLogic):
    @staticmethod
    def response(request: AccountLinkRequest) -> AccountLinkResponse:
        return AccountLinkResponse(
            request_id=request.request_id, status=request.status, expires_at=request.expires_at,
            initiator_platform=request.initiator_platform, initiator_user_id=request.initiator_user_id,
            recipient_user_id=request.recipient_user_id,
        )

    @staticmethod
    def code_digest(request_id: UUID, code: str) -> str:
        return sha256(f'{request_id}:{code}'.encode()).hexdigest()

    @staticmethod
    def platform_id(user, platform: AccountLinkPlatform) -> int | None:
        return user.tg_id if platform == 'telegram' else user.ds_id

    async def create(self, recipient_id: int, platform: AccountLinkPlatform) -> AccountLinkResponse:
        initiator = await self.dao.user.query_by_user_id(self.user_id)
        if initiator is None or self.platform_id(initiator, platform) is None:
            raise AccountLinkPlatformMissingError()
        if platform == 'telegram':
            discord = await self.dao.ds_user.find_one_or_none({'ds_id': recipient_id})
            recipient = await self.dao.user.query_by_user_id(discord.user_id) if discord and discord.user_id else None
        else:
            recipient = await self.dao.user.query_by_tg_id(recipient_id)
        if recipient is None:
            raise AccountLinkRecipientNotFoundError()
        telegram, discord_owner = (initiator, recipient) if platform == 'telegram' else (recipient, initiator)
        self.check_accounts(initiator, recipient, platform)
        if await self.dao.achievement.has_achievement_data(recipient.id):
            raise AccountLinkAchievementDataError()

        requests = self.store.account_link
        if not await requests.allow_delivery(initiator.id, recipient_id, platform):
            raise AccountLinkRateLimitExceededError()
        request_id = uuid4()
        code = f'{randbelow(10**8):08d}'
        request = AccountLinkRequest(
            request_id=request_id, telegram_user_id=telegram.id, telegram_id=telegram.tg_id,
            discord_user_id=discord_owner.id, discord_id=discord_owner.ds_id,
            former_telegram_id=discord_owner.tg_id, former_discord_id=telegram.ds_id,
            initiator_platform=platform,
            expires_at=datetime.now(timezone.utc) + requests.ttl,
            code_digest=self.code_digest(request_id, code),
            status='delivering',
        )
        username = initiator.tg_user.username if platform == 'telegram' and initiator.tg_user else None
        if not await requests.create_with_delivery(request, code, username):
            raise AccountLinkAlreadyPendingError()
        return self.response(request)

    @classmethod
    def check_accounts(cls, initiator, recipient, platform: AccountLinkPlatform) -> None:
        other = 'discord' if platform == 'telegram' else 'telegram'
        if cls.platform_id(initiator, other) is not None or initiator.id == recipient.id:
            raise AccountLinkAlreadyLinkedError()
        if initiator.is_ban or recipient.is_ban:
            raise AccountLinkAccountBannedError()
        if recipient.setting.get('block_account_link_codes', False):
            raise AccountLinkCodesBlockedError()

    async def get_request(self, request_id: UUID, platform: AccountLinkPlatform) -> AccountLinkRequest:
        request = await self.store.account_link.get(request_id)
        if request is not None:
            if platform == request.initiator_platform or request.status == 'completed':
                owner_id = request.initiator_user_id
            else:
                owner_id = request.recipient_user_id
            if self.user_id == owner_id:
                return request
        raise AccountLinkNotFoundError()

    async def current(self, platform: AccountLinkPlatform) -> CurrentAccountLink:
        request_id = await self.store.account_link.current_request_id(self.user_id)
        if request_id is not None:
            try:
                request = await self.get_request(request_id, platform)
            except AccountLinkNotFoundError:
                pass
            else:
                return CurrentAccountLink(request=self.response(request))
        return CurrentAccountLink()

    async def unlink(self, platform: AccountLinkPlatform) -> None:
        user = await self.dao.user.query_by_user_id(self.user_id)
        if user is None:
            raise AccountLinkAccountNotFoundError()

        # Match the lock order used when linking accounts.
        discord = await self.dao.ds_user.lock_by_ds_id(user.ds_id) if user.ds_id is not None else None
        if not await self.dao.user.lock_inventories(self.user_id):
            raise AccountLinkAccountNotFoundError()
        session = self.dao.session
        await session.refresh(user)
        if user.ds_id is not None and (discord is None or discord.ds_id != user.ds_id):
            raise AccountLinkAccountsChangedError()
        if self.platform_id(user, platform) is None:
            raise AccountLinkPlatformMissingError()
        if user.is_ban:
            raise AccountLinkAccountBannedError('Отвязка для заблокированного аккаунта недоступна.')

        removed_tg_id, removed_ds_id = None, None
        if platform == 'telegram':
            removed_ds_id = user.ds_id
            user.ds_user = None
        else:
            removed_tg_id = user.tg_id
            user.tg_id = None

        if removed_tg_id is not None or removed_ds_id is not None:
            settings = (user._setting or {}).copy()
            if settings.get('notify_platform') not in {None, 'auto', platform}:
                user.setting = settings | {'notify_platform': platform}
        else:
            # Recover the detached ID if PostgreSQL committed before Redis was updated.
            if platform == 'telegram':
                removed_ds_id = await self.store.user.get_ds_id(user.id)
            else:
                removed_tg_id = await self.store.user.get_tg_id(user.id)

        await session.commit()
        await self.store.user.transfer_account_cache(
            user.id, removed_tg_id, removed_ds_id, user.id, user.tg_id, user.ds_id,
        )

    async def close(self, request_id: UUID, platform: AccountLinkPlatform):
        try:
            async with self.store.account_link.lock(request_id):
                request = await self.get_request(request_id, platform)
                status = 'cancelled' if platform == request.initiator_platform else 'declined'
                if request.status == status:
                    return self.response(request)
                if request.status not in {'pending', 'delivering', 'telegram_confirmed', 'discord_confirmed'}:
                    raise AccountLinkClosedError()
                request.status = status
                request.code_digest = ''
                if not await self.store.account_link.save(request):
                    raise AccountLinkExpiredError()
                return self.response(request)
        except LockError as error:
            raise AccountLinkBusyError() from error

    async def confirm(
        self, request_id: UUID, platform: AccountLinkPlatform, code: str | None,
    ) -> AccountLinkResponse:
        try:
            async with self.store.account_link.lock(request_id):
                request = await self.get_request(request_id, platform)
                if request.status == 'completed':
                    return self.response(request)
                if platform != request.initiator_platform:
                    return await self.confirm_recipient(request, platform, code)
                return await self.confirm_initiator(request, code)
        except LockError as error:
            raise AccountLinkBusyError() from error

    async def confirm_recipient(
        self, request: AccountLinkRequest, platform: AccountLinkPlatform, code: str | None,
    ) -> AccountLinkResponse:
        if code is not None:
            raise AccountLinkUnexpectedCodeError()
        confirmed = 'discord_confirmed' if platform == 'discord' else 'telegram_confirmed'
        if request.status == confirmed:
            return self.response(request)
        if request.status != 'pending':
            raise AccountLinkNotReadyError()
        user = await self.dao.user.query_by_user_id(self.user_id)
        expected = request.telegram_id if platform == 'telegram' else request.discord_id
        if user is None or self.platform_id(user, platform) != expected:
            raise AccountLinkRecipientChangedError()
        if user.setting.get('block_account_link_codes', False):
            raise AccountLinkCodesBlockedError()
        request.status = confirmed
        if not await self.store.account_link.save(request):
            raise AccountLinkExpiredError()
        return self.response(request)

    async def confirm_initiator(self, request: AccountLinkRequest, code: str | None) -> AccountLinkResponse:
        if code is None:
            raise AccountLinkCodeRequiredError()
        confirmed = 'discord_confirmed' if request.initiator_platform == 'telegram' else 'telegram_confirmed'
        if request.status != confirmed:
            raise AccountLinkConfirmationRequiredError()
        if not compare_digest(self.code_digest(request.request_id, code), request.code_digest):
            request.attempts += 1
            if request.attempts >= 5:
                request.status = 'locked'
                request.code_digest = ''
            await self.store.account_link.save(request)
            raise AccountLinkInvalidCodeError()
        await self.transfer(request)
        request.status = 'completed'
        request.code_digest = ''
        await self.store.account_link.save(request)
        return self.response(request)

    async def transfer(self, request: AccountLinkRequest) -> None:
        discord = await self.dao.ds_user.lock_by_ds_id(request.discord_id)
        if discord is None or discord.user_id not in {request.discord_user_id, request.initiator_user_id}:
            raise AccountLinkDiscordOwnerChangedError()

        initiator_id, former_owner_id = request.initiator_user_id, request.recipient_user_id
        await self.dao.user.lock_inventories(initiator_id, former_owner_id)
        initiator = await self.dao.user.query_by_user_id(initiator_id)
        former_owner = await self.dao.user.query_by_user_id(former_owner_id)
        if initiator is None:
            raise AccountLinkInitiatorNotFoundError()
        if former_owner is None:
            # PostgreSQL may have committed the transfer before Redis acknowledged it.
            if initiator.tg_id != request.telegram_id or initiator.ds_id != request.discord_id:
                raise AccountLinkAccountNotFoundError()
        else:
            await self.transfer_accounts(request, initiator, former_owner, discord)

        to_discord = request.initiator_platform == 'discord'
        await self.store.user.transfer_account_cache(
            former_owner_id,
            request.telegram_id if to_discord else request.former_telegram_id,
            request.former_discord_id if to_discord else request.discord_id,
            initiator_id, request.telegram_id, request.discord_id,
        )

    async def transfer_accounts(self, request: AccountLinkRequest, initiator, former_owner, discord: DsUserDB):
        from_telegram = request.initiator_platform == 'telegram'
        telegram, discord_owner = (initiator, former_owner) if from_telegram else (former_owner, initiator)
        if (
            telegram.tg_id != request.telegram_id or telegram.ds_id != request.former_discord_id
            or discord_owner.tg_id != request.former_telegram_id or discord.user_id != discord_owner.id
        ):
            raise AccountLinkAccountsChangedError()
        self.check_accounts(initiator, former_owner, request.initiator_platform)
        if request.expires_at <= datetime.now(timezone.utc):
            raise AccountLinkExpiredError()

        if await self.dao.achievement.has_achievement_data(former_owner.id):
            raise AccountLinkAchievementDataError()

        await self.dao.record_organ_account_removal(
            former_owner.id, actor_user_id=initiator.id, reason='account_merged',
        )
        session = self.dao.session
        if from_telegram:
            former_owner.ds_user = None
        else:
            former_owner.tg_id = None
        await self.dao.flush()
        if not from_telegram:
            # Reload the relationship after detaching so account deletion preserves the Telegram profile.
            await session.refresh(former_owner, ['tg_user'])
        await self.dao.user.delete_one_by_id(former_owner.id)
        if from_telegram:
            initiator.ds_user = discord
        else:
            initiator.tg_id = request.telegram_id
        initiator.setting = initiator.setting | {'notify_platform': 'discord', 'get_notify': True}
        await session.commit()
