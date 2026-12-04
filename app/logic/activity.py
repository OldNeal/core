from datetime import datetime, time, timedelta, timezone

from app.db.models.item import InventoryDB
from app.logic.achievement import AchievementLogic
from app.logic.base import with_user
from app.exception.base import UserDontFind
from app.exception.item import ItemDontFindException
from config import settings
from app.validate.api.base import AnswerActivityPoints, AnswerActivityPointsLimit, AnswerActivityPointsGlobalLimitReset
from app.logic.item import ItemLogic
from app.logging.achievement import ANSWER_REWARD, MESSAGE_REWARD

ACTIVITY_POINTS_TAG = 'activity_point'
ACTIVITY_POINTS_MESSAGE = 10
GET_ACTIVITY_POINTS_LIMIT_MESSAGE = 1200
MIN_ACTIVITY_POINTS_QUESTION = 15


@with_user(
    'get_activity_points_message',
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

    async def get_activity_points_message(self, count: int = 1):
        now = datetime.now(timezone.utc)
        next_utc_midnight = datetime.combine(now.date() + timedelta(days=1), time.min, tzinfo=timezone.utc)
        seconds_until_reset = int((next_utc_midnight - now).total_seconds()) + 1
        points = await self.store.activity.check_activity_points(
            self.user_id,
            count * ACTIVITY_POINTS_MESSAGE * settings.activity_points_factor,
            seconds_until_reset,
            GET_ACTIVITY_POINTS_LIMIT_MESSAGE
        )
        points, total = await self.change_activity_points(self.user, points, MESSAGE_REWARD)
        await AchievementLogic(self.dao).record_reward(self.user.id, MESSAGE_REWARD, points, message_count=count)
        await self.dao.flush()
        self.botlog.get_activity_points(points, total, MESSAGE_REWARD, recipient_user_id=self.user.id, achievement_tracked=True)
        return AnswerActivityPoints(
            user=self.return_query_body(self.user),
            purpose=self.return_query_body(self.user),
            activity_points=total,
            get_activity_points=points,
        )

    async def get_activity_points_question(self, difficulty: int):
        points, total = await self.change_activity_points(
            self.user,
            MIN_ACTIVITY_POINTS_QUESTION * max(1, difficulty),
            ANSWER_REWARD,
        )
        await AchievementLogic(self.dao).record_reward(self.user.id, ANSWER_REWARD, points)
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
