import json
from collections.abc import Iterable
from typing import TYPE_CHECKING
from time import time
from uuid import uuid4

from app.redis.base import BaseHashs, BaseStore
from app.validate.api.organ import OrganApplication, OrganInvitation
from config import settings as global_settings

if TYPE_CHECKING:
    from app.db.models.main import UserDB


class MessageHashs(BaseHashs):
    LIMIT_EXHAUSTED = 'message:telegram:notify:limit-exhausted'
    GET_ACTIVITY_POINT = 'message:telegram:notify:get-activity-point'
    ACHIEVEMENT = 'message:telegram:notify:achievement'
    MADNESS = 'message:telegram:notify:madness:{action}'
    ITEM = 'message:telegram:notify:item:{action}'
    ORGAN = 'message:telegram:notify:organ:{action}'

    @classmethod
    def madness(cls, action: str):
        if action not in {'warning', 'threshold', 'protection_end', 'loss'}:
            raise ValueError('Unknown madness notification action')
        return cls.MADNESS.format(action=action)

    @classmethod
    def organ(cls, action: str):
        if action not in {
            'rank', 'titul', 'kick', 'give', 'invite', 'announcement',
            'application_created', 'application_accepted', 'application_declined',
        }:
            raise ValueError('Unknown organization notification action')
        return cls.ORGAN.format(action=action)

    @classmethod
    def item(cls, action: str):
        if action not in {'give', 'take', 'transfer', 'letter'}:
            raise ValueError('Unknown item notification action')
        return cls.ITEM.format(action=action)


class MessageStore(BaseStore):
    hashs_cls = MessageHashs
    hashs: type[MessageHashs]

    async def save_madness_notification(
        self, action, tg_id, ds_id, settings, user_id, points, threshold, result=None,
        *, stage=None, effects=None,
    ):
        key = self.hashs.madness(action)
        if not self._notifications_enabled(settings, f'notify_madness_{action}', True):
            return 0
        payload = {
            'user_id': user_id, 'points': points, 'threshold': threshold,
            'stage': stage or '', 'effects': json.dumps(effects or [], ensure_ascii=False),
        }
        if action == 'loss':
            payload['result'] = result
        return await self._enqueue(key, tg_id, ds_id, settings, payload)

    async def save_achievement_notification(self, tg_id, ds_id, settings, name, emodzi, rewards):
        if not self._notifications_enabled(settings, 'notify_achievement', True):
            return 0
        return await self._enqueue(self.hashs.ACHIEVEMENT, tg_id, ds_id, settings, {
            'name': name, 'emodzi': emodzi, 'rewards': rewards,
        })

    async def save_limit_notification(self, user: 'UserDB', kind: str, counter_key: str, limit: int) -> int:
        if not self._notifications_enabled(user.setting, 'notify_limits', global_settings.TELEGRAM_NOTIFY_LIMITS):
            return 0
        deliveries = self._deliveries(
            self.hashs.LIMIT_EXHAUSTED, user.tg_id, user.ds_id, user.setting,
            {'user_id': user.id, 'limit_kind': kind, 'limit': limit},
        )
        if not deliveries:
            return 0
        deliveries = {
            key: {field: str(value) for field, value in payload.items()}
            for key, payload in deliveries.items()
        }
        # Check exhaustion and enqueue all deliveries atomically, once per counter lifetime.
        return await self.client.eval("""
            if tonumber(redis.call('GET', KEYS[1]) or '0') < tonumber(ARGV[1]) then
                return 0
            end
            local ttl = redis.call('PTTL', KEYS[1])
            if ttl <= 0 then return 0 end
            if not redis.call('SET', KEYS[2], '1', 'NX', 'PX', ttl) then return 0 end
            local deliveries = cjson.decode(ARGV[2])
            for key, payload in pairs(deliveries) do
                for field, value in pairs(payload) do
                    redis.call('HSET', key, field, tostring(value))
                end
            end
            return 1
        """, 2, counter_key, self.hashs.limit_notified(counter_key), limit, json.dumps(deliveries))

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
        *, ds_id: int | None = None, letter_text: str | None = None,
    ):
        if not self._notifications_enabled(
            settings, 'notify_item_transfer', global_settings.TELEGRAM_NOTIFY_ITEM_TRANSFER,
        ):
            return 0
        payload = {
            'user_id': user_id,
            'sender_id': sender_id,
            'sender_name': sender_name or '',
            'item_id': item_id,
            'item_name': item_name,
            'item_emodzi': item_emodzi or '',
            'quantity': quantity,
            'remaining': remaining,
        }
        action = 'transfer'
        if letter_text is not None:
            payload['text'] = letter_text
            action = 'letter'
        return await self._enqueue(self.hashs_cls.item(action), tg_id, ds_id, settings, payload)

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

    async def save_organ_announcement(
        self, *, actor_id: int, actor_name: str | None, organ_id: int,
        organ_name: str, text: str, recipients: Iterable['UserDB'],
    ) -> int:
        key = self.hashs_cls.organ('announcement')
        payload = {
            'actor_id': actor_id, 'actor_name': actor_name or '',
            'organ_id': organ_id, 'organ_name': organ_name, 'text': text,
        }
        queued_recipients = 0
        async with self.client.pipeline() as pipe:
            for recipient in recipients:
                settings = recipient.setting
                if not self._notifications_enabled(settings, 'notify_organ', global_settings.TELEGRAM_NOTIFY_ORGAN):
                    continue
                deliveries = self._deliveries(
                    key, recipient.tg_id, recipient.ds_id, settings, {**payload, 'user_id': recipient.id},
                )
                for delivery_key, delivery in deliveries.items():
                    pipe.hset(delivery_key, mapping=delivery)
                queued_recipients += bool(deliveries)
            if queued_recipients:
                await pipe.execute()
        return queued_recipients

    def organ_invitation_deliveries(
        self, invitation: OrganInvitation, *, tg_id: int | None, ds_id: int | None,
        inviter_name: str | None, settings: dict,
    ) -> dict[str, dict[str, str | int]]:
        if not self._notifications_enabled(settings, 'notify_organ', global_settings.TELEGRAM_NOTIFY_ORGAN):
            return {}
        return self._deliveries(self.hashs_cls.organ('invite'), tg_id, ds_id, settings, {
            'invitation_id': str(invitation.invitation_id),
            'user_id': invitation.recipient_user_id,
            'actor_id': invitation.inviter_user_id,
            'actor_name': inviter_name or '',
            'organ_id': invitation.organ_id,
            'organ_name': invitation.organ_name,
            'expires_at_ms': int(invitation.expires_at.timestamp() * 1000),
        })

    def organ_application_deliveries(
        self, application: OrganApplication, applicant: 'UserDB', reviewer: 'UserDB',
    ) -> dict[str, dict[str, str | int]]:
        settings = reviewer.setting
        if not self._notifications_enabled(settings, 'notify_organ', global_settings.TELEGRAM_NOTIFY_ORGAN):
            return {}
        return self._deliveries(
            self.hashs_cls.organ('application_created'), reviewer.tg_id, reviewer.ds_id, settings, {
                'application_id': str(application.application_id),
                'user_id': reviewer.id,
                'actor_id': applicant.id,
                'actor_name': applicant.name or '',
                'organ_id': application.organ_id,
                'organ_name': application.organ_name,
                'expires_at_ms': int(application.expires_at.timestamp() * 1000),
            },
        )

    @staticmethod
    def _deliveries(key, tg_id, ds_id, settings, payload) -> dict[str, dict[str, str | int]]:
        interval = settings.get('notify_batch_interval', 'off')
        if interval in {'5', '15', '30', '60'} and not key.endswith((':invite', ':application_created')):
            seconds = int(interval) * 60
            now = time()
            payload = {
                **payload,
                'queued_at': int(now * 1000),
                'batch_due_at': (int(now) // seconds + 1) * seconds,
            }
        platform = settings.get('notify_platform', 'auto')
        telegram_key = f'{key}:{uuid4().hex}'
        send_discord = platform in {'discord', 'both'} or (platform == 'auto' and ds_id is not None)
        send_telegram = platform in {'telegram', 'both'} or (platform == 'auto' and tg_id is not None)
        deliveries = {}
        if send_discord and ds_id is not None:
            discord_key = telegram_key.replace('message:telegram:', 'message:discord:', 1)
            discord_payload = {**payload, 'ds_id': ds_id}
            if tg_id is not None:
                discord_payload.update(tg_id=tg_id, telegram_queued=int(send_telegram))
            deliveries[discord_key] = discord_payload
        if tg_id is not None and (send_telegram or (send_discord and ds_id is None)):
            telegram_payload = {**payload, 'tg_id': tg_id}
            if send_discord and ds_id is None:
                telegram_payload['discord_error'] = 'unlinked'
            deliveries[telegram_key] = telegram_payload
        return deliveries

    async def _enqueue(self, key, tg_id, ds_id, settings, payload):
        async with self.client.pipeline() as pipe:
            for delivery_key, delivery in self._deliveries(key, tg_id, ds_id, settings, payload).items():
                pipe.hset(delivery_key, mapping=delivery)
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
