from functools import partial

from starlette.concurrency import run_in_threadpool

from app.db.dao.models import DAO
from app.exception.achievement import MetricsHistoryAlreadyRestored
from app.logic.achievement import AchievementLogic
from app.logic.activity import ACTIVITY_POINTS_MESSAGE
from app.logging.achievement import read_historical_rewards
from app.redis.store import store
from app.service.base import BaseService
from app.validate.api.achievement import AnswerMetricsRestore
from config import settings


class AchievementService(BaseService):
    async def restore_metrics(self, user_id: int) -> AnswerMetricsRestore:
        redis = store.achievement
        if await redis.history_restored(user_id):
            raise MetricsHistoryAlreadyRestored()

        logic = AchievementLogic(DAO(self.session))
        question_ids = await logic.dao.user_metrics.authored_question_ids(user_id)
        rewards = await run_in_threadpool(read_historical_rewards, user_id, question_ids)
        await logic.lock_user(user_id)
        metrics = await logic.dao.user_metrics.get_or_create(user_id)
        if metrics.history_restored:
            await redis.mark_history_restored(user_id)
            raise MetricsHistoryAlreadyRestored()

        points_per_message = ACTIVITY_POINTS_MESSAGE * settings.activity_points_factor
        if not await logic.restore(metrics, rewards, points_per_message):
            return AnswerMetricsRestore(status='no_history')
        self.session.info.setdefault('after_commit', []).append(
            partial(redis.mark_history_restored, user_id),
        )
        return AnswerMetricsRestore(status='restored')
