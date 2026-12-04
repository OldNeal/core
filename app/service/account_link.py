from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.exception.account_link import (
    AccountLinkRecipientRequiredError,
    AccountLinkWrongPlatformError,
)
from app.logic.account_link import AccountLinkLogic
from app.service.base import BaseService
from app.validate.api.account_link import (
    AccountLinkPlatform, AccountLinkResponse, ConfirmDiscordAccountLink, CreateAccountLink, CurrentAccountLink,
)


class AccountLinkService(BaseService):
    def __init__(self, session: AsyncSession, user_id: int, platform: AccountLinkPlatform):
        super().__init__(session, user_id)
        self.platform = platform
        self.logic = AccountLinkLogic(session, user_id)

    async def create(self, query: CreateAccountLink) -> AccountLinkResponse:
        recipient_id = query.discord_id if self.platform == 'telegram' else query.telegram_id
        if recipient_id is None:
            raise AccountLinkRecipientRequiredError()
        return await self.logic.create(recipient_id, self.platform)

    async def status(self, request_id: UUID) -> AccountLinkResponse:
        request = await self.logic.get_request(request_id, self.platform)
        return self.logic.response(request)

    async def current(self) -> CurrentAccountLink:
        return await self.logic.current(self.platform)

    async def close(self, request_id: UUID) -> AccountLinkResponse:
        return await self.logic.close(request_id, self.platform)

    async def unlink(self) -> None:
        await self.logic.unlink(self.platform)

    async def confirm(
        self, request_id: UUID, platform: AccountLinkPlatform, query: ConfirmDiscordAccountLink,
    ) -> AccountLinkResponse:
        if self.platform != platform:
            raise AccountLinkWrongPlatformError()
        code = query.code.get_secret_value() if query.code is not None else None
        return await self.logic.confirm(request_id, platform, code)
