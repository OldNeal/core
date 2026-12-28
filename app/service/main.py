from app.logic.main import MainLogic
from app.service.base import BaseService
from app.validate.api.base import DiscordServerBody
from app.validate.api.chat import ChatSettingDefault, QueryChatUpdate

class MainService(BaseService):
    def __init__(self, session, user_id: int | None = None, purpose_user_id: int | None = None, is_admin: bool = False):
        super().__init__(session, user_id, purpose_user_id, is_admin)
        self.logic = MainLogic(session, user_id=user_id, purpose_user_id=purpose_user_id, is_admin=self.is_admin)

    async def info(self):
        return await self.logic.info()

    async def settings(self):
        return await self.logic.settings()

    async def settings_values(self):
        return await self.logic.settings_values()

    async def settings_redact(self, parametrs: dict):
        return await self.logic.settings_redact(parametrs)

    async def settings_default(self, default):
        return await self.logic.settings_default(default)

    async def update(self, user):
        return await self.logic.update(user)

    async def update_discord_server(self, data: DiscordServerBody):
        return await self.logic.update_discord_server(data)
    
    async def get_telegram(self, tg_id: int | None = None):
        return await self.logic.get_telegram(tg_id)

    async def update_chat(self, chat_id: int | None, data: QueryChatUpdate):
        return await self.logic.update_chat(chat_id, data)

    async def get_chat(self, chat_id: int | None, tg_id: int | None):
        return await self.logic.get_chat(chat_id, tg_id)

    async def delete_chat(self, chat_id: int | None, tg_id: int | None):
        return await self.logic.delete_chat(chat_id, tg_id)

    async def chat_settings(self, chat_id: int | None):
        return await self.logic.chat_settings(chat_id)

    async def chat_settings_values(self, chat_id: int | None):
        return await self.logic.chat_settings_values(chat_id)

    async def chat_settings_redact(self, chat_id: int | None, parametrs: dict):
        return await self.logic.chat_settings_redact(chat_id, parametrs)

    async def chat_settings_default(self, chat_id: int | None, default: ChatSettingDefault):
        return await self.logic.chat_settings_default(chat_id, default)

    async def search_users(
        self,
        user_id: int | None = None,
        tg_id: int | None = None,
        username: str | None = None,
        name: str | None = None,
        page: int | None = None,
        per_page: int = 5,
        *,
        ds_id: int | None = None,
        without_organ: bool = False,
    ):
        return await self.logic.search_users(
            user_id, tg_id, username, name, page, per_page, ds_id=ds_id, without_organ=without_organ,
        )

    async def list_users(
        self,
        page: int | None = None,
        per_page: int = 5,
        *,
        without_organ: bool = False,
    ):
        return await self.logic.list_users(page, per_page, without_organ=without_organ)

    async def delete_user(self, user_id: int):
        return await self.logic.delete_user(user_id)
