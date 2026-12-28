from functools import partial

from fastapi import HTTPException
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from redis.exceptions import RedisError
from sqlalchemy.exc import IntegrityError

from app.logic.achievement import AchievementLogic
from app.logic.base import BaseLogic, with_user
from app.validate.api.achievement import AchievementShowcase, AnswerProfileInfo
from app.validate.api.base import (
    AnswerChatBody, AnswerDiscordServerBody, AnswerUserBody,
    AnswerUsersBody, DiscordServerBody, QueryUserUpdate,
)
from app.validate.api.chat import AnswerChatSetting, AnswerChatSettingValues, ChatSettingDefault, QueryChatUpdate
from app.exception.base import ParametrValidationException, UserDontFind
from app.logic.setting import ChatSetting, UserSetting
from app.validate.api.user import AnswerUserSetting, AnswerUserSettingValues, UserSettingDefault

@with_user(
    'settings',
    'settings_values',
    'settings_redact',
    'settings_default',
)
class MainLogic(BaseLogic):
    async def _account_settings(self) -> UserSetting:
        rows = await self.dao.achievement.showcase(self.user.id)
        return UserSetting(self.user.setting | {'displayed_achievements': [code for code, _ in rows]})

    async def settings(self):
        setting = await self._account_settings()
        return AnswerUserSetting(user=self.return_query_body(self.user), settings=setting.validate)

    async def settings_values(self):
        setting = await self._account_settings()
        return AnswerUserSettingValues(user=self.return_query_body(self.user), values=setting.public_values)

    async def settings_redact(self, parametrs: dict):
        setting = UserSetting(self.user.setting | {'name': self.user._name})
        showcase = None
        if 'displayed_achievements' in parametrs:
            try:
                showcase = AchievementShowcase.model_validate({'codes': parametrs['displayed_achievements']})
            except ValidationError as exc:
                errors = [
                    dict(error, loc=('body', 'parametrs', 'displayed_achievements', *error['loc'][1:]))
                    for error in exc.errors()
                ]
                raise RequestValidationError(errors) from exc
        setting.update(parametrs)
        if showcase is not None:
            await AchievementLogic(self.dao.session).set_showcase(self.user.id, showcase)
        values = setting.model_dump_db()
        values.pop('displayed_achievements', None)
        self.user.setting = values
        self.dao.user.update_obj(self.user, setting.model_dump(exclude={'displayed_achievements'}))
        await self.dao.flush()
        return await self.settings()

    async def settings_default(self, default: UserSettingDefault):
        setting = UserSetting(self.user.setting | {'name': self.user._name})
        if default.is_all:
            setting.to_default()
            self.user.setting = {}
            self.user.name = None
            self.user.emodzi = None
            self.user.custom_emodzi_id = None
            self.user.description = None
        elif default.group:
            self.user.setting = setting.to_default(default.group)
            if default.group == 'appearance':
                self.user.name = None
                self.user.emodzi = None
                self.user.custom_emodzi_id = None
                self.user.description = None
        elif default.parametr:
            if default.parametr in UserSetting._all_fields():
                values = setting.model_dump_db()
                values.pop(default.parametr, None)
                self.user.setting = values
            else:
                setting.check_tag({default.parametr: None})
            if default.parametr in {'name', 'emodzi', 'custom_emodzi_id', 'description'}:
                setattr(self.user, default.parametr, None)
        else:
            raise ParametrValidationException('Укажите параметр, группу или is_all')
        if default.is_all or default.group == 'appearance' or (
            not default.group and default.parametr == 'displayed_achievements'
        ):
            await AchievementLogic(self.dao.session).set_showcase(self.user.id, AchievementShowcase(codes=[]))
        await self.dao.flush()
        return await self.settings()

    async def info(self):
        user = await self.get_user()
        body = self.return_query_body(user)
        achievements = await AchievementLogic(self.dao.session).profile_showcase(user.id)
        return AnswerProfileInfo(user=body, purpose=body, achievements=achievements).to_query(user)

    async def update(self, data: QueryUserUpdate):
        discord = None
        telegram = None
        if data.discord is not None:
            # The upsert locks the account until its profile is linked and committed.
            discord = await self.dao.ds_user.upsert(**data.discord.model_dump())
            if self.user_id is not None and self.user_id != discord.user_id:
                raise HTTPException(status_code=409, detail='Discord ID не привязан к указанному пользователю')
            user = await self.dao.user.query_by_user_id(discord.user_id) if discord.user_id is not None else None
        else:
            if data.telegram is not None:
                # Reuse the platform profile after unlinking and serialize registrations for this Telegram ID.
                telegram = await self.dao.tguser.upsert(**data.telegram.model_dump())
                if self.user_id is not None:
                    await self.dao.user.lock_inventories(self.user_id)
            user = await self.dao.user.query_by_user_id(self.user_id) if self.user_id is not None else None
            if user is None and telegram is not None:
                user = await self.dao.user.query_by_tg_id(telegram.tg_id)
        created = user is None
        if user is None:
            user = await self.dao.user.add({})
        if telegram is not None:
            if (user.tg_id is not None or user.ds_user is not None) and user.tg_id != telegram.tg_id:
                raise HTTPException(status_code=409, detail='Telegram ID не привязан к указанному пользователю')
            user.tg_user = telegram
            user.tg_id = telegram.tg_id
            await self.dao.flush()
        if discord is not None:
            if created:
                user.ds_user = discord
                await self.dao.flush()
            user_id, tg_id, ds_id = user.id, user.tg_id, discord.ds_id

            async def cache_discord_user():
                await self.store.user.cache_user(user_id, tg_id, ds_id)

            self.dao.session.info.setdefault('after_commit', []).append(cache_discord_user)
        else:
            await self.store.user.cache_user(user.id, user.tg_id, user.ds_id)
        if created:
            self.botlog.user_create(user.id, user.tg_id)
        return self.return_query_body(user)

    async def update_discord_server(self, data: DiscordServerBody) -> AnswerDiscordServerBody:
        server = await self.dao.ds_server.upsert(**data.model_dump())
        server_id = server.id

        async def cache_discord_server():
            await self.store.chat.cache_discord_server(server_id, data.ds_id)

        self.dao.session.info.setdefault('after_commit', []).append(cache_discord_server)
        return AnswerDiscordServerBody(
            server_id=server_id,
            discord=DiscordServerBody.model_validate(server),
        )

    async def get_telegram(self, tg_id: int | None = None):
        if not tg_id is None:
            user = await self.dao.user.query_by_tg_id(tg_id)
        elif not self.purpose_user_id is None:
            user = await self.dao.user.query_by_user_id(self.purpose_user_id)
        else:
            raise ParametrValidationException('Вы не указали айди пользователя')
        if user is None:
            raise UserDontFind()
        await self.store.user.cache_user(user.id, user.tg_id, user.ds_id)
        return self.return_query_body(user)

    async def update_chat(self, chat_id: int | None, data: QueryChatUpdate) -> AnswerChatBody:
        telegram = data.telegram
        created = False
        if chat_id is None:
            chat, created = await self.dao.chat.get_or_create_by_tg_id(telegram.tg_id)
        else:
            chat = await self.dao.chat.lock_by_id(chat_id)
            if chat is None:
                raise HTTPException(status_code=404, detail='Чат не найден')
            if chat.tg_id is not None and chat.tg_id != telegram.tg_id:
                raise HTTPException(status_code=409, detail='У чата уже есть другой Telegram ID')
            if chat.tg_id is None:
                chat.tg_id = telegram.tg_id
                try:
                    await self.dao.flush()
                except IntegrityError as exc:
                    if getattr(exc.orig, 'sqlstate', None) != '23505':
                        raise
                    raise HTTPException(status_code=409, detail='Telegram ID уже привязан к другому чату') from exc

        if 'owner_id' in data.model_fields_set:
            chat.owner_id = data.owner_id
            try:
                await self.dao.flush()
            except IntegrityError as exc:
                if getattr(exc.orig, 'sqlstate', None) != '23503':
                    raise
                raise HTTPException(status_code=404, detail='Владелец чата не найден') from exc

        await self.dao.tgchat.upsert_info(**telegram.model_dump())
        saved_chat_id = chat.id

        async def cache_chat():
            await self.store.chat.cache_chat(saved_chat_id, telegram.tg_id)

        callbacks = self.dao.session.info.setdefault('after_commit', [])
        callbacks.append(cache_chat)
        if created:
            async def log_chat_create():
                self.botlog.chat_create(saved_chat_id, telegram.tg_id)

            callbacks.append(log_chat_create)
        return AnswerChatBody.from_chat(chat, telegram=telegram)

    async def _chat_for_settings(self, chat_id: int | None, *, lock: bool = False):
        if chat_id is None:
            raise ParametrValidationException('Укажите заголовок chat_id')
        if lock:
            chat = await self.dao.chat.lock_by_id(chat_id)
        else:
            chat = await self.dao.chat.find_one_or_none_by_id(chat_id)
        if chat is None:
            raise HTTPException(status_code=404, detail='Чат не найден')
        return chat

    async def chat_settings(self, chat_id: int | None) -> AnswerChatSetting:
        chat = await self._chat_for_settings(chat_id)
        setting = ChatSetting(chat.setting)
        return AnswerChatSetting(chat=AnswerChatBody.from_chat(chat), settings=setting.validate)

    async def chat_settings_values(self, chat_id: int | None) -> AnswerChatSettingValues:
        chat = await self._chat_for_settings(chat_id)
        return AnswerChatSettingValues(chat=AnswerChatBody.from_chat(chat), values=ChatSetting(chat.setting).public_values)

    async def chat_settings_redact(self, chat_id: int | None, parametrs: dict) -> AnswerChatSetting:
        chat = await self._chat_for_settings(chat_id, lock=True)
        setting = ChatSetting(chat.setting).update(parametrs)
        chat.setting = setting.model_dump_db()
        await self.dao.flush()
        return AnswerChatSetting(chat=AnswerChatBody.from_chat(chat), settings=setting.validate)

    async def chat_settings_default(self, chat_id: int | None, default: ChatSettingDefault) -> AnswerChatSetting:
        if sum((default.is_all, default.group is not None, default.parametr is not None)) != 1:
            raise ParametrValidationException('Укажите один параметр, группу или is_all')

        chat = await self._chat_for_settings(chat_id, lock=True)
        setting = ChatSetting(chat.setting)
        if default.parametr is not None:
            setting.check_tag({default.parametr: None})
            setting.update({default.parametr: setting._field_default(default.parametr)})
            chat.setting = setting.model_dump_db()
        else:
            if default.group is not None and not setting._group_fields(default.group):
                raise ParametrValidationException('Группа настроек чата не найдена')
            chat.setting = setting.to_default(default.group)
        await self.dao.flush()
        return AnswerChatSetting(chat=AnswerChatBody.from_chat(chat), settings=setting.validate)

    async def _find_chat(self, chat_id: int | None, tg_id: int | None, *, lock: bool = False):
        if chat_id is not None:
            lookup = self.dao.chat.lock_by_id if lock else self.dao.chat.find_one_or_none_by_id
            chat = await lookup(chat_id)
        elif tg_id is not None:
            chat = await self.dao.chat.query_by_tg_id(tg_id, lock=lock)
        else:
            raise ParametrValidationException('Укажите заголовок chat_id или параметр tg_id')
        if chat is None or (tg_id is not None and chat.tg_id != tg_id):
            raise HTTPException(status_code=404, detail='Чат не найден')
        return chat

    async def get_chat(self, chat_id: int | None, tg_id: int | None) -> AnswerChatBody:
        chat = await self._find_chat(chat_id, tg_id)

        try:
            await self.store.chat.cache_chat(chat.id, chat.tg_id)
        except RedisError:
            self.botlog.logger.exception('Не удалось сохранить ID чата в Redis', chat_id=chat.id)

        return AnswerChatBody.from_chat(chat)

    async def delete_chat(self, chat_id: int | None, tg_id: int | None) -> AnswerChatBody:
        chat = await self._find_chat(chat_id, tg_id, lock=True)
        response = AnswerChatBody.from_chat(chat)
        if chat.tg_id is not None:
            await self.dao.tgchat.delete_many({'tg_id': chat.tg_id})
        await self.dao.chat.delete_many({'id': chat.id})
        self.dao.session.info.setdefault('after_commit', []).append(
            partial(self.store.chat.delete_chat, chat.id, chat.tg_id),
        )
        return response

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
        if (
            user_id is None
            and tg_id is None
            and ds_id is None
            and not (username and username.strip().lstrip('@').strip())
            and not (name and name.strip())
        ):
            raise ParametrValidationException('Укажите хотя бы один параметр поиска')
        users, count = await self.dao.user.search_users_paginated(
            user_id,
            tg_id,
            username,
            name,
            page,
            per_page,
            ds_id=ds_id,
            without_organ=without_organ,
        )
        return AnswerUsersBody(
            search_value=self.check_is_not_none(user_id, tg_id, ds_id, username, name),
            users=[self.return_query_body(user) for user in users],
            count=count,
            page=self.pagination(page, per_page, count),
            )

    async def list_users(
        self,
        page: int | None = None,
        per_page: int = 5,
        *,
        without_organ: bool = False,
    ):
        users, count = await self.dao.user.search_users_paginated(
            page=page, per_page=per_page, without_organ=without_organ,
        )
        return AnswerUsersBody(
            users=[self.return_query_body(user) for user in users],
            count=count,
            page=self.pagination(page, per_page, count),
            )


    async def delete_user(self, user_id: int):
        if user_id != self.user_id:
            self.check_permission()
        if not await self.dao.user.lock_organ_membership(user_id):
            raise UserDontFind()
        await self.dao.record_organ_account_removal(user_id, actor_user_id=self.user_id, reason='account_deleted')
        user = await self.dao.user.query_by_user_id(user_id)
        if user is None:
            raise UserDontFind()

        response = self.return_query_body(user)
        ds_id = response.discord.ds_id if response.discord else None
        await self.dao.user.delete_one_by_id(user_id)
        await self.store.user.delete_user(user.id, user.tg_id)
        if ds_id is not None:
            async def delete_discord_user():
                await self.store.user.delete_discord_user(user_id, ds_id)

            self.dao.session.info.setdefault('after_commit', []).append(delete_discord_user)
        return response
