from uuid import uuid4

from app.redis.base import BaseHashs, BaseStore
from config import settings as global_settings


class MessageHashs(BaseHashs):
    GET_ACTIVITY_POINT = 'message:telegram:notify:get-activity-point'
    ITEM = 'message:telegram:notify:item:{action}'
    ORGAN = 'message:telegram:notify:organ:{action}'

    @classmethod
    def organ(cls, action: str):
        if action not in {'rank', 'titul', 'kick', 'give'}:
            raise ValueError('Unknown organization notification action')
        return cls.ORGAN.format(action=action)

    @classmethod
    def item(cls, action: str):
        if action not in {'give', 'take', 'transfer'}:
            raise ValueError("action must be 'give', 'take' or 'transfer'")
        return cls.ITEM.format(action=action)


class MessageStore(BaseStore):
    hashs_cls = MessageHashs
    hashs: type[MessageHashs]

    async def save_activity_point_notification(
        self,
        tg_id: int | None,
        user_id: int,
        points: int,
        reason: str,
        settings: dict,
        *,
        ds_id: int | None = None,
    ):
        if not self._notifications_enabled(
            settings,
            'notify_activity_points',
            global_settings.TELEGRAM_NOTIFY_ACTIVITY_POINTS,
        ):
            return 0
        key = self.hashs_cls.GET_ACTIVITY_POINT
        return await self._enqueue(
            key, tg_id, ds_id, settings, {
                'user_id': user_id,
                'points': points,
                'reason': reason,
            },
        )

    async def save_item_notification(
        self,
        action: str,
        tg_id: int | None,
        user_id: int,
        item_id: int,
        quantity: int,
        remaining: int,
        settings: dict,
        item_name: str,
        item_emodzi: str | None = None,
        *, ds_id: int | None = None,
    ):
        global_enabled = {
            'give': global_settings.TELEGRAM_NOTIFY_ITEM_GIVE,
            'take': global_settings.TELEGRAM_NOTIFY_ITEM_TAKE,
        }[action]
        if not self._notifications_enabled(
            settings,
            f'notify_item_{action}',
            global_enabled,
        ):
            return 0
        return await self._enqueue(
            self.hashs_cls.item(action), tg_id, ds_id, settings, {
                'user_id': user_id,
                'item_id': item_id,
                'item_name': item_name,
                'item_emodzi': item_emodzi or '',
                'quantity': quantity,
                'remaining': remaining,
            },
        )

    async def save_item_transfer_notification(
        self, tg_id: int | None, user_id: int, sender_id: int,
        sender_name: str | None, item_id: int, item_name: str,
        item_emodzi: str | None, quantity: int, remaining: int, settings: dict,
        *, ds_id: int | None = None,
    ):
        if not self._notifications_enabled(
            settings, 'notify_item_transfer', global_settings.TELEGRAM_NOTIFY_ITEM_TRANSFER,
        ):
            return 0
        return await self._enqueue(self.hashs_cls.item('transfer'), tg_id, ds_id, settings, {
            'user_id': user_id,
            'sender_id': sender_id,
            'sender_name': sender_name or '',
            'item_id': item_id,
            'item_name': item_name,
            'item_emodzi': item_emodzi or '',
            'quantity': quantity,
            'remaining': remaining,
        })

    async def save_organ_notification(
        self, action: str, tg_id: int | None, user_id: int,
        actor_id: int, actor_name: str | None, organ_id: int,
        organ_name: str, settings: dict, old_value=None, new_value=None,
        *, ds_id: int | None = None,
    ):
        key = self.hashs_cls.organ(action)
        if not self._notifications_enabled(
            settings, 'notify_organ', global_settings.TELEGRAM_NOTIFY_ORGAN,
        ):
            return 0
        return await self._enqueue(key, tg_id, ds_id, settings, {
            'user_id': user_id,
            'actor_id': actor_id,
            'actor_name': actor_name or '',
            'organ_id': organ_id,
            'organ_name': organ_name,
            'old_value': '' if old_value is None else str(old_value),
            'new_value': '' if new_value is None else str(new_value),
        })

    async def _enqueue(self, key, tg_id, ds_id, settings, payload):
        platform = settings.get('notify_platform', 'auto')
        telegram_key = f'{key}:{uuid4().hex}'
        send_discord = platform in {'discord', 'both'} or (platform == 'auto' and ds_id is not None)
        send_telegram = platform in {'telegram', 'both'} or (platform == 'auto' and tg_id is not None)

        async with self.client.pipeline() as pipe:
            if send_discord and ds_id is not None:
                discord_key = telegram_key.replace('message:telegram:', 'message:discord:', 1)
                discord_payload = {**payload, 'ds_id': ds_id}
                if tg_id is not None:
                    discord_payload.update(tg_id=tg_id, telegram_queued=int(send_telegram))
                pipe.hset(discord_key, mapping=discord_payload)
            if tg_id is not None and (send_telegram or (send_discord and ds_id is None)):
                telegram_payload = {**payload, 'tg_id': tg_id}
                if send_discord and ds_id is None:
                    telegram_payload['discord_error'] = 'unlinked'
                pipe.hset(telegram_key, mapping=telegram_payload)
            return sum(await pipe.execute())

    @staticmethod
    def _notifications_enabled(
        account_settings: dict,
        notification_type: str,
        globally_enabled: bool,
    ) -> bool:
        return (
            global_settings.TELEGRAM_NOTIFICATIONS_ENABLED
            and globally_enabled
            and account_settings.get('get_notify', True)
            and account_settings.get(notification_type, True)
        )
