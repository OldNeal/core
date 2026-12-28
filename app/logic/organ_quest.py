from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from random import choice
from zoneinfo import ZoneInfo

from app.constants import MAX_STACK_QUANTITY, ORGAN_POINTS_TAG
from app.db.models.item import InventoryDB
from app.db.models.organ import DEFAULT_WAREHOUSE_NAME, OrganDB, OrganQuestProgressDB, OrganQuestWeekDB
from app.exception.item import ItemDontFindException
from app.exception.organ import DontMemberError
from app.logic.base import BaseLogic
from app.logic.item import ItemLogic
from app.validate.api.organ import AnswerOrganQuest, AnswerOrganQuestRanking, OrganQuestWeek


MOSCOW = ZoneInfo('Europe/Moscow')


@dataclass(frozen=True)
class Quest:
    code: str
    name: str
    kind: str
    target: int
    reward: int
    participants: int = 1


QUESTS = (
    Quest('answers_5', 'Викторина · 5 правильных ответов', 'answers', 5, 1),
    Quest('answers_10', 'Викторина · 10 правильных ответов', 'answers', 10, 2),
    Quest('answers_25', 'Викторина · 25 правильных ответов', 'answers', 25, 5),
    Quest('answers_50', 'Викторина · 50 правильных ответов', 'answers', 50, 10),
    Quest('answers_75', 'Викторина · 75 правильных ответов', 'answers', 75, 15),

    Quest('activity_500', 'Общая активность · 500 очков', 'activity', 500, 1),
    Quest('activity_1000', 'Общая активность · 1 000 очков', 'activity', 1_000, 2),
    Quest('activity_2500', 'Общая активность · 2 500 очков', 'activity', 2_500, 5),
    Quest('activity_5000', 'Общая активность · 5 000 очков', 'activity', 5_000, 10),
    Quest('activity_7500', 'Общая активность · 7 500 очков', 'activity', 7_500, 15),

    Quest('team_5_1', 'Командная викторина · 5 участников по 1 ответу', 'team', 1, 1, participants=5),
    Quest('team_5_2', 'Командная викторина · 5 участников по 2 ответа', 'team', 2, 2, participants=5),
    Quest('team_5_5', 'Командная викторина · 5 участников по 5 ответов', 'team', 5, 5, participants=5),
    Quest('team_5_10', 'Командная викторина · 5 участников по 10 ответов', 'team', 10, 10, participants=5),
    Quest('team_5_15', 'Командная викторина · 5 участников по 15 ответов', 'team', 15, 15, participants=5),
)


def current_week() -> date:
    today = datetime.now(MOSCOW).date()
    return today - timedelta(days=today.weekday())


def advance(week: OrganQuestWeekDB, result: OrganQuestProgressDB, user_id: int, amount: int) -> int:
    if week.kind != 'team':
        completed, result.progress = divmod(result.progress + amount, week.target)
        return completed

    balances = result.contributions.copy()
    key = str(user_id)
    balances[key] = balances.get(key, 0) + amount
    # Use the largest balances first so a surplus can help the next group.
    leaders = sorted(balances, key=balances.get, reverse=True)[:week.participants]
    completed = 0
    if len(leaders) == week.participants and balances[leaders[-1]] >= week.target:
        for participant in leaders:
            balances[participant] -= week.target
        completed = 1
    result.contributions = balances
    best = sorted(balances.values(), reverse=True)[:week.participants]
    result.progress = sum(min(value, week.target) for value in best)
    return completed


class OrganQuestLogic(BaseLogic):
    async def ensure_week(self, start: date) -> OrganQuestWeekDB:
        week = await self.dao.organ_quest.week(start)
        if week is None:
            week = await self.dao.organ_quest.create_week(start, asdict(choice(QUESTS)))
        return week

    @staticmethod
    def _info(week: OrganQuestWeekDB) -> OrganQuestWeek:
        return OrganQuestWeek(
            week_start=week.week_start, week_end=week.week_start + timedelta(days=7),
            code=week.code, name=week.name, kind=week.kind, target=week.target,
            participants=week.participants, reward=week.reward,
        )

    async def _warehouse(self, organ: OrganDB):
        return await self.dao.warehouse.reward_warehouse(organ.id, organ.setting.get('quest_warehouse_id'))

    async def record(self, rewards: dict[int, int], *, correct_user_id: int | None = None) -> None:
        if correct_user_id is None and not any(rewards.values()):
            return
        # A request can arrive before the Monday job has committed.
        week = await self.ensure_week(current_week())
        if week.kind == 'activity':
            amounts = {user_id: points for user_id, points in rewards.items() if points > 0}
        elif correct_user_id is not None:
            amounts = {correct_user_id: 1}
        else:
            return
        if not amounts:
            return
        organs = await self.dao.organ_quest.member_organs(list(amounts))
        for user_id, organ in organs.items():
            await self._credit(week, organ, user_id, amounts[user_id])

    async def _credit(self, week: OrganQuestWeekDB, organ: OrganDB, user_id: int, amount: int) -> None:
        result = await self.dao.organ_quest.find_one_or_none({'week_id': week.id, 'organ_id': organ.id})
        if result is None:
            result = OrganQuestProgressDB(
                week_id=week.id, organ_id=organ.id, organ_name=organ.name,
                points=0, completions=0, progress=0, contributions={},
            )
            self.dao.session.add(result)
        result.organ_name = organ.name
        completed = advance(week, result, user_id, amount)
        if completed:
            points = completed * week.reward
            result.completions += completed
            result.points += points
            warehouse = await self._warehouse(organ)
            if warehouse is None:
                warehouse = await self.dao.warehouse.add({'organ_id': organ.id, 'name': DEFAULT_WAREHOUSE_NAME})
            await self._award_item(warehouse.id, points)

    async def _award_item(self, warehouse_id: int, points: int) -> None:
        sketch = await self.dao.item_sketch.query_by_tag(ORGAN_POINTS_TAG)
        if sketch is None:
            raise ItemDontFindException()
        inventory = await self.dao.inventory.query_by_warehouse_id(warehouse_id)
        if inventory is None:
            inventory = InventoryDB(warehouse_id=warehouse_id)
            self.dao.session.add(inventory)
            await self.dao.flush()
        items = ItemLogic(self.dao.session)
        stacks = await items._item_stacks(inventory, sketch.id)
        while points:
            quantity = min(points, MAX_STACK_QUANTITY)
            await items._credit_item(stacks, inventory.id, sketch.id, quantity, {})
            points -= quantity

    async def info(self) -> AnswerOrganQuest:
        member = await self.dao.member.query_by_user_id(self.user_id)
        if member is None:
            raise DontMemberError(user_id=self.user_id)
        week = await self.ensure_week(current_week())
        result = await self.dao.organ_quest.find_one_or_none({'week_id': week.id, 'organ_id': member.organ_id})
        warehouse = await self._warehouse(member.organ)
        sketch = await self.dao.item_sketch.query_by_tag(ORGAN_POINTS_TAG)
        if sketch is None:
            raise ItemDontFindException()
        return AnswerOrganQuest(
            quest=self._info(week), organ_id=member.organ_id, organ_name=member.organ.name,
            points=result.points if result else 0, completions=result.completions if result else 0,
            progress=result.progress if result else 0, contributions=result.contributions if result else {},
            warehouse_id=warehouse.id if warehouse else None, reward_item=ItemLogic.item_info(sketch),
        )

    async def ranking(self, weeks_ago: int, page: int, per_page: int) -> AnswerOrganQuestRanking | None:
        start = current_week() - timedelta(weeks=weeks_ago)
        week = await self.dao.organ_quest.week(start) if weeks_ago else await self.ensure_week(start)
        if week is None:
            return None
        results, count = await self.dao.organ_quest.ranking(week.id, page, per_page)
        return AnswerOrganQuestRanking(
            quest=self._info(week), results=results, page=self.pagination(page, per_page, count), count=count,
        )
