from dataclasses import asdict, dataclass
from datetime import date, datetime
from functools import partial
from zoneinfo import ZoneInfo

from starlette.concurrency import run_in_threadpool

from app.db.models.achievement import UserMetricsDB
from app.db.models.item import InventoryDB
from app.constants import ACHIEVEMENT_POINTS_TAG, MAX_STACK_QUANTITY
from app.db.models.main import UserDB
from app.exception.achievement import AchievementNotEarned, AchievementNotFound, MetricsHistoryAlreadyRestored
from app.exception.item import ItemDontFindException
from app.exception.base import UserDontFind
from app.logic.achievement_catalog import ACHIEVEMENT_CATALOG, ACHIEVEMENTS_BY_METRIC, Achievement, AchievementRarity
from app.logic.base import BaseLogic
from app.logic.item import ItemLogic
from app.constants import ACTIVITY_POINTS_MESSAGE
from app.logging.achievement import MESSAGE_REWARD, REWARD_FIELDS, read_historical_rewards
from app.validate.api.achievement import (
    AchievementBalance, AchievementCatalogEntry, AchievementProgress, AchievementShowcase, AchievementStatistics,
    AnswerMetricsRestore, ProfileAchievement, AchievementSeriesPage,
)
from config import settings


MOSCOW = ZoneInfo('Europe/Moscow')


@dataclass
class AnswerMetrics:
    total: int = 0
    correct: int = 0
    streak: int = 0
    longest_streak: int = 0
    leading_streak: int = 0

    def record(self, correct: bool):
        if correct:
            if self.total == self.correct:
                self.leading_streak += 1
            self.correct += 1
            self.streak += 1
            self.longest_streak = max(self.longest_streak, self.streak)
        else:
            self.streak = 0
        self.total += 1

    def followed_by(self, newer: 'AnswerMetrics') -> 'AnswerMetrics':
        # A streak can cross the import boundary only through the newer prefix.
        return AnswerMetrics(
            total=self.total + newer.total,
            correct=self.correct + newer.correct,
            streak=self.streak + newer.streak if newer.total == newer.correct else newer.streak,
            longest_streak=max(self.longest_streak, newer.longest_streak, self.streak + newer.leading_streak),
            leading_streak=self.leading_streak + newer.leading_streak if self.total == self.correct else self.leading_streak,
        )


def _within_activity_window(previous: date | None, today: date) -> bool:
    return previous is not None and 0 <= (today - previous).days <= 2


class AchievementLogic(BaseLogic):
    async def lock_user(self, user_id: int):
        if not await self.dao.user.lock_inventories(user_id):
            raise UserDontFind()

    async def _change_points(self, user_id: int, points: int) -> bool:
        # Callers hold the same user lock used by inventory transfers.
        items = ItemLogic(self.dao.session)
        sketch = await self.dao.item_sketch.query_by_tag(ACHIEVEMENT_POINTS_TAG)
        if sketch is None:
            raise ItemDontFindException()
        inventory = await self.dao.inventory.query_by_user_id(user_id)
        stacks = await items._item_stacks(inventory, sketch.id)
        if points < 0:
            if sum(stack.quantity for stack in stacks) < -points:
                return False
            await items._take_items(stacks, -points)
            return True
        if inventory is None:
            inventory = InventoryDB(user_id=user_id)
            self.dao.session.add(inventory)
            await self.dao.flush()
        while points:
            quantity = min(points, MAX_STACK_QUANTITY)
            await items._credit_item(stacks, inventory.id, sketch.id, quantity, {})
            points -= quantity
        return True

    async def award(self, user_id: int, candidates: dict[str, int]) -> set[str]:
        awarded = await self.dao.achievement.award(user_id, candidates)
        if not awarded:
            return awarded
        definitions = {entry.code: entry for entry in ACHIEVEMENT_CATALOG}
        if any(code.rpartition('_')[0] in ('world_first_zero', 'world_first_ga') and code.rpartition('_')[2].isdecimal() for code in awarded):
            definitions.update({entry.code: entry for entry in await self._definitions()})
        for code in sorted(awarded):
            entry = definitions.get(code)
            if entry is None:
                prefix, _, suffix = code.rpartition('_')
                if suffix.isdecimal() and prefix in ('world_first_zero', 'world_first_ga'):
                    entry = definitions[prefix]
            if entry is not None:
                rewards = ((entry.resource_reward,) if entry.resource_reward else ()) + entry.additional_rewards
                reward_lines = [f'{candidates[code]} 🏅 Очки достижений'] if candidates[code] else []
                for reward in rewards:
                    await self.grant_resource_reward(user_id, reward.item_tag, reward.quantity)
                    sketch = await self.dao.item_sketch.query_by_tag(reward.item_tag)
                    reward_lines.append(f'{reward.quantity} {sketch.emodzi or "📦"} {sketch.name}')
                user = await self.dao.user.query_by_user_id(user_id)
                self.dao.session.info.setdefault('after_commit', []).append(partial(
                    self.store.message.save_achievement_notification, user.tg_id, user.ds_id, user.setting,
                    entry.name, entry.emodzi, '\n'.join(reward_lines),
                ))
        points = sum(candidates[code] for code in awarded)
        if points:
            await self._change_points(user_id, points)
        await self.dao.achievement.record_points(user_id, points)
        await self.award_points_milestones(user_id)
        return awarded

    async def award_points_milestones(self, user_id: int) -> None:
        total = await self.dao.achievement.total_earned(user_id)
        eligible = {entry.code: entry.points for entry in ACHIEVEMENT_CATALOG
                    if entry.metric == 'achievement_points_earned' and total >= entry.threshold}
        if eligible:
            awarded = await self.award(user_id, eligible)
            for code in sorted(awarded):
                self.dao.session.info.setdefault('after_commit', []).append(
                    partial(self.botlog.achievement_award, user_id, code, eligible[code]),
                )

    async def award_eligible(self, metrics: UserMetricsDB, *fields: str) -> set[str]:
        # Metric writers hold the user lock before updating the snapshot.
        eligible = {
            entry.code: entry
            for field in fields
            for entry in ACHIEVEMENTS_BY_METRIC[field]
            if entry.value(metrics) >= entry.threshold
        }
        awarded = await self.award(
            metrics.user_id, {code: entry.points for code, entry in eligible.items()},
        )
        for code in sorted(awarded):
            entry = eligible[code]
            self.dao.session.info.setdefault('after_commit', []).append(
                partial(self.botlog.achievement_award, metrics.user_id, code, entry.points),
            )
        return awarded

    async def grant_resource_reward(self, user_id: int, item_tag: str, quantity: int):
        items = ItemLogic(self.dao.session)
        user = await self.dao.user.query_by_user_id(user_id)
        sketch = await self.dao.item_sketch.query_by_tag(item_tag)
        if sketch is None:
            raise ItemDontFindException()
        inventory = await self.dao.inventory.query_by_user_id(user_id)
        if inventory is None:
            inventory = InventoryDB()
            user.inventory = inventory
            await self.dao.flush()
        stacks = await items._item_stacks(inventory, sketch.id)
        await items._credit_item(stacks, inventory.id, sketch.id, quantity, {})


    async def spend_points(self, user_id: int, points: int) -> bool:
        await self.lock_user(user_id)
        if points <= 0:
            raise ValueError('Сумма списания должна быть положительной')
        spent = await self._change_points(user_id, -points)
        if spent:
            await self.dao.achievement.record_points(user_id, points, spent=True)
        if spent:
            self.dao.session.info.setdefault('after_commit', []).append(
                partial(self.botlog.achievement_spend, user_id, points),
            )
        return spent

    async def record_reward(self, user_id: int, reason: str, points: int, *, message_count: int = 0):
        metrics = await self.dao.user_metrics.get_or_create(user_id)
        fields = []
        if reason == MESSAGE_REWARD and message_count > 0:
            metrics.messages += message_count
            fields.append('messages')
        if points > 0:
            field = REWARD_FIELDS[reason]
            setattr(metrics, field, getattr(metrics, field) + points)
            fields.append(field)
            fields.append('total_points')
            today = datetime.now(MOSCOW).date()
            if metrics.last_active_day != today:
                await self.dao.user_metrics.add_activity_days(user_id, {today})
                if metrics.last_active_day is not None and today < metrics.last_active_day:
                    await self.rebuild_activity_streak(metrics)
                else:
                    self.advance_activity_day(metrics, today)
                fields.append('longest_activity_streak')
        await self.award_eligible(metrics, *fields)

    async def record_answer(self, user_id: int, difficulty: int, correct: bool):
        metrics = await self.dao.user_metrics.get_or_create(user_id)
        overall = AnswerMetrics(**metrics.answers_overall)
        overall.record(correct)
        metrics.answers_overall = asdict(overall)
        key = str(difficulty)
        answers = AnswerMetrics(**metrics.answers_by_difficulty.get(key, {}))
        answers.record(correct)
        metrics.answers_by_difficulty = metrics.answers_by_difficulty | {key: asdict(answers)}
        fields = ['answers_overall.total']
        if correct:
            fields.extend(('answers_overall.correct', 'answers_overall.longest_streak'))
        else:
            fields.append('answers_overall.incorrect')
        await self.award_eligible(metrics, *fields)

    async def record_question_created(self, user_id: int):
        metrics = await self.dao.user_metrics.get_or_create(user_id)
        metrics.questions_created += 1
        await self.award_eligible(metrics, 'questions_created')

    async def record_newspaper_notify(self, user_id: int):
        await self.lock_user(user_id)
        metrics = await self.dao.user_metrics.get_or_create(user_id)
        metrics.newspaper_notifies += 1
        today = datetime.now(MOSCOW).date()
        if metrics.last_newspaper_notify_day != today:
            length = self.current_newspaper_notify_streak(metrics, today) + 1
            metrics.newspaper_notify_streak_length = length
            metrics.longest_newspaper_notify_streak = max(metrics.longest_newspaper_notify_streak, length)
            metrics.last_newspaper_notify_day = today
        await self.award_eligible(metrics, 'newspaper_notifies', 'longest_newspaper_notify_streak')

    @staticmethod
    def current_newspaper_notify_streak(metrics: UserMetricsDB, today: date | None = None) -> int:
        today = today or datetime.now(MOSCOW).date()
        if _within_activity_window(metrics.last_newspaper_notify_day, today):
            return metrics.newspaper_notify_streak_length
        return 0

    @staticmethod
    def current_activity_streak(metrics: UserMetricsDB, today: date | None = None) -> int:
        # Evaluate expiry at read time so the Moscow date boundary needs no background job.
        today = today or datetime.now(MOSCOW).date()
        return metrics.activity_streak_length if _within_activity_window(metrics.last_active_day, today) else 0

    @staticmethod
    def advance_activity_day(metrics: UserMetricsDB, day: date):
        metrics.activity_streak_length = AchievementLogic.current_activity_streak(metrics, day) + 1
        metrics.longest_activity_streak = max(metrics.longest_activity_streak, metrics.activity_streak_length)
        metrics.last_active_day = day

    async def rebuild_activity_streak(self, metrics: UserMetricsDB):
        metrics.last_active_day = None
        metrics.activity_streak_length = 0
        metrics.longest_activity_streak = 0
        for day in await self.dao.user_metrics.activity_days(metrics.user_id):
            self.advance_activity_day(metrics, day)

    async def restore(
        self,
        metrics: UserMetricsDB,
        rewards: list[tuple[datetime, str, int]],
        points_per_message: int,
    ) -> bool:
        user_id = metrics.user_id
        old_answers = await self.dao.user_metrics.historical_answers(user_id)
        old_questions = await self.dao.user_metrics.historical_questions_created(user_id)
        if not (rewards or old_answers or old_questions):
            await self.award_eligible(metrics, *ACHIEVEMENTS_BY_METRIC)
            return False

        days = set()
        for occurred_at, reason, points in rewards:
            field = REWARD_FIELDS[reason]
            setattr(metrics, field, getattr(metrics, field) + points)
            days.add(occurred_at.astimezone(MOSCOW).date())
            if reason == MESSAGE_REWARD and points_per_message > 0 and points % points_per_message == 0:
                metrics.messages += points // points_per_message
        await self.dao.user_metrics.add_activity_days(user_id, days)
        await self.rebuild_activity_streak(metrics)

        overall = AnswerMetrics()
        answers_by_difficulty: dict[str, AnswerMetrics] = {}
        for difficulty, correct in old_answers:
            overall.record(correct)
            key = str(difficulty)
            if key not in answers_by_difficulty:
                answers_by_difficulty[key] = AnswerMetrics()
            answers_by_difficulty[key].record(correct)

        combined = metrics.answers_by_difficulty.copy()
        for key, historical in answers_by_difficulty.items():
            live = AnswerMetrics(**combined.get(key, {}))
            combined[key] = asdict(historical.followed_by(live))
        metrics.answers_by_difficulty = combined
        metrics.answers_overall = asdict(overall.followed_by(AnswerMetrics(**metrics.answers_overall)))
        metrics.questions_created += old_questions
        metrics.history_restored = True
        self.dao.session.info.setdefault('after_commit', []).append(
            partial(self.botlog.achievement_restore, user_id),
        )
        await self.award_eligible(metrics, *ACHIEVEMENTS_BY_METRIC)
        return True

    async def restore_metrics(self, user_id: int) -> AnswerMetricsRestore:
        redis = self.store.achievement
        if await redis.history_restored(user_id):
            raise MetricsHistoryAlreadyRestored()

        rewards = await self._historical_rewards(user_id)
        await self.lock_user(user_id)
        metrics = await self.dao.user_metrics.get_or_create(user_id)
        if metrics.history_restored:
            await redis.mark_history_restored(user_id)
            raise MetricsHistoryAlreadyRestored()

        points_per_message = ACTIVITY_POINTS_MESSAGE * settings.activity_points_factor
        if not await self.restore(metrics, rewards, points_per_message):
            return AnswerMetricsRestore(status='no_history')
        self.dao.session.info.setdefault('after_commit', []).append(
            partial(redis.mark_history_restored, user_id),
        )
        return AnswerMetricsRestore(status='restored')

    async def _historical_rewards(self, user_id: int) -> list[tuple[datetime, str, int]]:
        question_ids = await self.dao.user_metrics.authored_question_ids(user_id)
        return await run_in_threadpool(read_historical_rewards, user_id, question_ids)

    async def backfill_user(self, user_id: int) -> None:
        await self.lock_user(user_id)
        metrics = await self.dao.user_metrics.get_or_create(user_id)
        if metrics.history_restored:
            await self.award_eligible(metrics, *ACHIEVEMENTS_BY_METRIC)
        else:
            rewards = await self._historical_rewards(user_id)
            await self.restore(metrics, rewards, ACTIVITY_POINTS_MESSAGE * settings.activity_points_factor)
        await self.award_points_milestones(user_id)

    async def _definitions(self) -> tuple[Achievement, ...]:
        from app.logic.achievement_catalog.catalog import scoped_history_achievements

        paths = await self.dao.path.ordered()
        ancients = await self.dao.greatancient.ordered()
        paths, ancients = scoped_history_achievements(paths, ancients)
        return (*ACHIEVEMENT_CATALOG, *paths.values(), *ancients.values())

    async def catalog(self) -> list[AchievementCatalogEntry]:
        return await self._catalog_entries(await self._definitions())

    async def _catalog_entries(self, definitions: tuple[Achievement, ...]) -> list[AchievementCatalogEntry]:
        entries = [AchievementCatalogEntry.model_validate(entry) for entry in definitions]
        if entries:
            tags = {entry.resource_reward.item_tag for entry in entries if entry.resource_reward is not None}
            tags.update(reward.item_tag for entry in entries for reward in entry.additional_rewards)
            tags.add(ACHIEVEMENT_POINTS_TAG)
            items = await self.dao.item_sketch.by_tags(tags)
            by_tag = {item.tag: ItemLogic.item_info(item) for item in items}
            for entry in entries:
                entry.points_item = by_tag.get(ACHIEVEMENT_POINTS_TAG)
                if entry.resource_reward is not None:
                    entry.resource_reward.item = by_tag.get(entry.resource_reward.item_tag)
                for reward in entry.additional_rewards:
                    reward.item = by_tag.get(reward.item_tag)
        return entries

    async def _load_user(self, user_id: int) -> UserDB:
        user = await self.dao.user.query_by_user_id(user_id, populate_existing=True)
        if user is None:
            raise UserDontFind()
        return user

    async def collection(self, user_id: int) -> list[AchievementProgress]:
        await self.reconcile_achievements(user_id)
        return await self._progress(user_id, await self._definitions())

    async def collection_page(
        self, user_id: int, page: int, per_page: int, show_all: bool, sort_progress: bool,
    ) -> AchievementSeriesPage:
        grouped = {}
        templates = {}
        for entry in await self.collection(user_id):
            prefix, _, suffix = entry.code.rpartition('_')
            template = prefix if show_all and prefix in ('world_first_zero', 'world_first_ga') and suffix.isdecimal() else None
            key = template or entry.metric
            grouped.setdefault(key, []).append(entry)
            templates[key] = template
        series = [(sorted(levels, key=lambda x: x.threshold), templates[key]) for key, levels in grouped.items()]
        if not show_all:
            series = [(levels, template) for levels, template in series if any(x.earned_at is not None for x in levels)]
        elif sort_progress:
            def progress(pair):
                levels, template = pair
                if template:
                    return sum(x.earned_at is not None for x in levels) / len(levels)
                target = next((x for x in levels if x.earned_at is None), None)
                return 1 if target is None or target.threshold <= 0 else min(max(target.current_value, 0), target.threshold) / target.threshold
            series.sort(key=progress, reverse=True)
        pages = (len(series) + per_page - 1) // per_page
        page = min(page, max(0, pages - 1))
        selected = series[page * per_page:(page + 1) * per_page]
        return AchievementSeriesPage(series=[levels for levels, _ in selected],
                                     templates=[template for _, template in selected], page=page, pages=pages)

    async def reconcile_achievements(self, user_id: int) -> None:
        await self.lock_user(user_id)
        from app.logic.achievement_history import HistoryAchievementLogic

        await HistoryAchievementLogic(self.dao.session).reconcile_personal(user_id)
        metrics = await self.dao.user_metrics.metrics(user_id)
        if metrics is not None:
            await self.award_eligible(metrics, *ACHIEVEMENTS_BY_METRIC)
        await self.award_points_milestones(user_id)

    async def profile_showcase(self, user_id: int) -> list[ProfileAchievement]:
        rows = await self.dao.achievement.showcase(user_id)
        if not rows:
            return []
        definitions = {entry.code: entry for entry in await self._definitions()}
        return [
            ProfileAchievement.model_validate({**asdict(definitions[code]), 'showcase_position': position})
            for code, position in rows
            if code in definitions
        ]

    async def _progress(self, user_id: int, definitions: tuple[Achievement, ...]) -> list[AchievementProgress]:
        user = await self._load_user(user_id)
        earned = {row.achievement_code: row for row in user.achievements}
        progress = []
        for definition, entry in zip(definitions, await self._catalog_entries(definitions), strict=True):
            row = earned.get(entry.code)
            progress.append(AchievementProgress(
                **entry.model_dump(), current_value=(
                    int(row is not None) if entry.metric.startswith('history.')
                    else (user.achievement_wallet.total_earned if user.achievement_wallet else 0)
                    if entry.metric == 'achievement_points_earned'
                    else definition.value(user.achievement_metrics)
                ),
                earned_at=row.created_at if row else None, earned_points=row.points if row else None,
                showcase_position=row.showcase_position if row else None,
            ))
        return progress

    async def achievement(self, user_id: int, code: str) -> list[AchievementProgress]:
        definitions = await self._definitions()
        selected = next((entry for entry in definitions if entry.code == code), None)
        if selected is None:
            raise AchievementNotFound()
        await self.reconcile_achievements(user_id)
        levels = tuple(entry for entry in definitions if entry.metric == selected.metric)
        return await self._progress(user_id, levels)

    async def balance(self, user_id: int) -> AchievementBalance:
        user = await self._load_user(user_id)
        wallet = user.achievement_wallet
        return AchievementBalance(
            balance=await self.dao.achievement.points_balance(user_id),
            total_earned=wallet.total_earned if wallet else 0,
            total_spent=wallet.total_spent if wallet else 0,
        )

    async def statistics(self, user_id: int) -> AchievementStatistics:
        user = await self._load_user(user_id)
        earned = {row.achievement_code for row in user.achievements}
        by_rarity = dict.fromkeys(AchievementRarity, 0)
        definitions = await self._definitions()
        for entry in definitions:
            if entry.code in earned:
                by_rarity[entry.rarity] += 1
        return AchievementStatistics(
            earned=len(earned), total=len(definitions), earned_by_rarity=by_rarity,
        )

    async def set_showcase(self, user_id: int, showcase: AchievementShowcase) -> AchievementShowcase:
        await self.lock_user(user_id)
        user = await self._load_user(user_id)
        earned = {row.achievement_code: row for row in user.achievements}
        if any(code not in earned for code in showcase.codes):
            raise AchievementNotEarned()
        for row in earned.values():
            if row.showcase_position is not None:
                row.showcase_position = None
        await self.dao.flush()
        for position, code in enumerate(showcase.codes, 1):
            earned[code].showcase_position = position
        self.dao.session.info.setdefault('after_commit', []).append(
            partial(self.botlog.achievement_showcase, user_id, tuple(showcase.codes)),
        )
        return showcase
