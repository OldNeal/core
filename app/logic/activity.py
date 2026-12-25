from datetime import datetime, time, timedelta, timezone

from app.db.models.item import InventoryDB
from app.exception.base import UserDontFind
from app.exception.item import ItemDontFindException
from app.constants import ACTIVITY_POINTS_MESSAGE
from app.logging.achievement import ANSWER_REWARD, MESSAGE_REWARD
from app.logic.achievement import AchievementLogic
from app.logic.base import with_user
from app.logic.buff import BuffEngine
from app.logic.buff_catalog import ANSWER_REWARD_ACTION, CATALOG
from app.logic.item import ItemLogic
from app.redis.activity import GET_ACTIVITY_POINTS_LIMIT_MESSAGE
from app.validate.api.base import (
    AnswerActivityPoints,
    AnswerActivityPointsGlobalLimitReset,
    AnswerActivityPointsLimit,
)
from config import settings


ACTIVITY_POINTS_TAG = 'activity_point'
ACTIVITY_POINTS_VOICE_MINUTE = 5
MIN_ACTIVITY_POINTS_QUESTION = 100
VOICE_REWARD = 'награда за голосовую активность Discord'


@with_user(
    'get_activity_points_message',
    'get_activity_points_voice',
    'get_activity_points_question',
    'get_activity_points_count',
    'get_activity_points_limit',
)
class ActivityLogic(ItemLogic):

    async def _activity_point_sketch(self):
        sketch = await self.dao.item_sketch.query_by_tag(ACTIVITY_POINTS_TAG)
        if sketch is None:
            raise ItemDontFindException()
        return sketch

    async def _activity_points_answer(self, admin, target, points: int = 0):
        sketch = await self._activity_point_sketch()
        stacks = await self._item_stacks(target.inventory, sketch.id)
        return AnswerActivityPoints(
            user=self.return_query_body(admin),
            purpose=self.return_query_body(target),
            activity_points=sum(item.quantity for item in stacks),
            get_activity_points=points,
        )

    async def change_activity_points(self, user, points: int, reason: str, *, notify: bool = True):
        if not await self.dao.user.lock_inventories(user.id):
            raise UserDontFind()
        sketch = await self._activity_point_sketch()
        inventory = await self.dao.inventory.query_by_user_id(user.id)
        if inventory is None:
            inventory = InventoryDB()
            user.inventory = inventory
            await self.dao.flush()
        stacks = await self._item_stacks(inventory, sketch.id)
        await self._credit_item(stacks, inventory.id, sketch.id, points, {})
        if points > 0:
            sketch = await self.dao.item_sketch.lock_by_tag(ACTIVITY_POINTS_TAG)
            if sketch is None:
                raise ItemDontFindException()
            sketch.all_counts_all_time += points
        if notify:
            await self.store.message.save_activity_point_notification(
                tg_id=user.tg_id,
                ds_id=user.ds_id,
                user_id=user.id,
                points=points,
                reason=reason,
                settings=user.setting,
            )
        return points, sum(item.quantity for item in stacks)

    async def _reserve_daily_activity_points(self, points: int, *, allow_partial: bool = False) -> int:
        now = datetime.now(timezone.utc)
        next_utc_midnight = datetime.combine(now.date() + timedelta(days=1), time.min, tzinfo=timezone.utc)
        seconds_until_reset = int((next_utc_midnight - now).total_seconds()) + 1
        return await self.store.activity.check_activity_points(
            self.user_id,
            points * settings.activity_points_factor,
            seconds_until_reset,
            GET_ACTIVITY_POINTS_LIMIT_MESSAGE,
            allow_partial=allow_partial,
        )

    async def get_activity_points_message(self, count: int = 1):
        points = await self._reserve_daily_activity_points(
            count * ACTIVITY_POINTS_MESSAGE,
            allow_partial=True,
        )
        points, total = await self.change_activity_points(self.user, points, MESSAGE_REWARD)
        await AchievementLogic(self.dao.session).record_reward(self.user.id, MESSAGE_REWARD, points, message_count=count)
        await self.dao.flush()
        self.botlog.get_activity_points(points, total, MESSAGE_REWARD, recipient_user_id=self.user.id, achievement_tracked=True)
        await self._notify_activity_limit()
        return self._activity_reward_answer(points, total)

    async def get_activity_points_voice(self, minutes: int) -> AnswerActivityPoints:
        if self.user.ds_id is None:
            raise UserDontFind()
        points = await self._reserve_daily_activity_points(
            min(minutes * ACTIVITY_POINTS_VOICE_MINUTE, GET_ACTIVITY_POINTS_LIMIT_MESSAGE),
            allow_partial=True,
        )
        points, total = await self.change_activity_points(self.user, points, VOICE_REWARD)
        await self.dao.flush()
        self.botlog.get_activity_points(points, total, VOICE_REWARD, recipient_user_id=self.user.id)
        await self._notify_activity_limit()
        return self._activity_reward_answer(points, total)

    async def _notify_activity_limit(self):
        await self.store.message.save_limit_notification(
            self.user, 'activity_points', self.store.activity.hashs.get_points(self.user.id),
            GET_ACTIVITY_POINTS_LIMIT_MESSAGE,
        )

    def _activity_reward_answer(self, points: int, total: int) -> AnswerActivityPoints:
        return AnswerActivityPoints(
            user=self.return_query_body(self.user),
            purpose=self.return_query_body(self.user),
            activity_points=total,
            get_activity_points=points,
        )

    async def get_activity_points_question(self, result_id: int, *, chat_id=None, server_id=None):
        async def award(effects):
            points = MIN_ACTIVITY_POINTS_QUESTION
            for key, value in effects.items():
                points += int(value) if CATALOG[key].kind == 'buff' else -int(value)
            points = max(0, points)
            result = await self._award_answer_points(points)
            return list(result), effects.keys() if points != MIN_ACTIVITY_POINTS_QUESTION else ()

        if not any(item.action == ANSWER_REWARD_ACTION for item in CATALOG.values()):
            return await self._award_answer_points(MIN_ACTIVITY_POINTS_QUESTION)
        result = await BuffEngine(self.dao.session).apply_action(
            self.user.id, f'answer:{result_id}', ANSWER_REWARD_ACTION, award,
            chat_id=chat_id, server_id=server_id,
        )
        return tuple(result)

    async def _award_answer_points(self, amount: int):
        if amount == 0:
            balance = await self._activity_points_answer(self.user, self.user)
            return 0, balance.activity_points
        points, total = await self.change_activity_points(self.user, amount, ANSWER_REWARD)
        await AchievementLogic(self.dao.session).record_reward(self.user.id, ANSWER_REWARD, points)
        await self.dao.flush()
        self.botlog.get_activity_points(points, total, ANSWER_REWARD, recipient_user_id=self.user.id, achievement_tracked=True)
        return points, total

    async def reset_activity_points_limit(self, purpose_user_id: int):
        self.check_permission()
        target = await self.get_user(purpose_user_id)
        await self.store.activity.reset_activity_points_limit(purpose_user_id)
        admin = await self.get_user(self.user_id)
        return await self._activity_points_answer(admin, target)

    async def reset_all_activity_points_limits(self):
        self.check_permission()
        deleted = await self.store.activity.reset_all_activity_points_limits()
        return AnswerActivityPointsGlobalLimitReset(deleted=deleted)


    async def get_activity_points_count(self):
        return await self._activity_points_answer(self.user, self.user)

    async def get_activity_points_limit(self):
        used, ttl = await self.store.activity.get_activity_points_limit(self.user_id)
        limit = GET_ACTIVITY_POINTS_LIMIT_MESSAGE
        return AnswerActivityPointsLimit(
            user=self.return_query_body(self.user),
            purpose=self.return_query_body(self.user),
            used=used,
            limit=limit,
            remaining=max(0, limit - used),
            ttl=ttl,
            points_per_message=ACTIVITY_POINTS_MESSAGE * settings.activity_points_factor,
        )
