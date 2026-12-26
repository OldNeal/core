from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from app.db.models.beyonder import PathDB
from app.db.models.main import UserDB
from app.logic.action_catalog import ACTIONS
from app.logic.buff import BuffEngine
from app.logic.buff_catalog import CATALOG, BuffDefinition
from app.validate.api.beyonder import MadnessInfo


MEDITATION_PRICE = ACTIONS['meditate'].price
CHECK_INTERVAL = 3
DAY = timedelta(days=1)
MADNESS = 'madness'
GROWTH = 'madness_growth'
CALMING = 'madness_calming'


@dataclass(frozen=True)
class MadnessStage:
    name: str
    effect: str


STAGES = {
    1: MadnessStage('Предупреждение', 'Достигнуто 80% порога безумия.'),
    2: MadnessStage('Критическое', 'При проверке каждые три дня возможно понижение, если защита закончилась.'),
}


def describe_stage(value: float) -> str:
    stage = STAGES[value]
    return f'{stage.name} — {stage.effect}'


CATALOG[MADNESS] = BuffDefinition(
    key=MADNESS, name='🌀 Безумие', description='Стадия зависит от очков безумия и вашей Последовательности.',
    kind='debuff', bonus='{value}', bonus_formatter=describe_stage,
    system_source='Безумие', action='madness_day',
)
CATALOG[GROWTH] = BuffDefinition(
    key=GROWTH, name='📈 Рост безумия', description='Ежедневно увеличивает очки безумия.',
    kind='debuff', bonus='+{value:g} безумия в день',
    system_source='Последовательность', action='madness_day',
)
CATALOG[CALMING] = BuffDefinition(
    key=CALMING, name='🧘 Успокоение', description='Ежедневно уменьшает очки безумия.',
    kind='buff', bonus='−{value:g} безумия в день',
    system_source='Последовательность', action='madness_day',
)


async def sync_rates(engine: BuffEngine, user: UserDB):
    """Keep the two permanent effects in sync with the current Sequence."""
    rule = RULES[user.beyonder.seq_number] if user.beyonder else None
    growth = await engine.sync_system(user.id, GROWTH, rule.growth + user.madness_bonus if rule else None)
    calming = await engine.sync_system(user.id, CALMING, rule.calming if rule else None)
    return [grant for grant in (growth, calming) if grant is not None]


async def sync_daily_effects(engine: BuffEngine, user: UserDB) -> int | None:
    await sync_rates(engine, user)
    return await sync_stage(engine, user)


async def daily_rates(engine: BuffEngine, user: UserDB) -> tuple[int, int]:
    grants = await sync_rates(engine, user)
    values, _ = engine.aggregate(grants, {'action': 'madness_day'})
    growth = int(values.get(GROWTH, 0))
    calming = int(values.get(CALMING, 0)) if user.beyonder else RULES[None].calming

    async def apply_modifiers(modifiers):
        extra_growth = sum(int(value) for key, value in modifiers.items() if CATALOG[key].kind == 'debuff')
        extra_calming = sum(int(value) for key, value in modifiers.items() if CATALOG[key].kind == 'buff')
        return (growth + extra_growth, calming + extra_calming), list(modifiers)

    await user.awaitable_attrs.member
    growth, calming = await engine._apply(user.id, 'madness_modifier', apply_modifiers, None, None, None)

    async def apply_reduction(modifiers):
        percent = min(100, sum(int(value) for key, value in modifiers.items() if CATALOG[key].kind == 'buff'))
        return (growth * (100 - percent) // 100, calming), list(modifiers) if growth else []

    return await engine._apply(user.id, 'madness_growth_reduction', apply_reduction, None, None, None)


def stage_level(points: int, threshold: int | None) -> int | None:
    if threshold is None:
        return None
    if points >= threshold:
        return 2
    if points * 5 >= threshold * 4:
        return 1
    return None


async def sync_stage(engine: BuffEngine, user: UserDB) -> int | None:
    state = madness_info(user)
    level = stage_level(state.points, state.threshold)
    grant = await engine.sync_system(user.id, MADNESS, level)
    if grant is None:
        return None
    values, _ = engine.aggregate([grant], {'action': 'madness_day'})
    return values.get(MADNESS)


@dataclass(frozen=True)
class MadnessRule:
    growth: int
    calming: int
    threshold: int | None


RULES = {
    None: MadnessRule(0, 30, None),
    -1: MadnessRule(30, 10, 600),
    0: MadnessRule(23, 10, 750),
    1: MadnessRule(17, 15, 900),
    2: MadnessRule(16, 15, 1050),
    3: MadnessRule(16, 15, 1200),
    4: MadnessRule(21, 20, 1350),
    5: MadnessRule(21, 20, 1500),
    6: MadnessRule(21, 20, 1650),
    7: MadnessRule(26, 25, 1800),
    8: MadnessRule(26, 25, 1950),
    9: MadnessRule(26, 25, 2100),
}


def path_affinity(old: PathDB, new: PathDB) -> int:
    if old.id == new.id:
        return 100
    return 95 if old.ga_id == new.ga_id else 1


def path_penalty(affinity: int, sequence: int = 9) -> tuple[int, int]:
    # Кривая даёт 15/1 при 95% и 3000/250 при 1%.
    factor = ((100 - affinity) / 99) ** 1.77
    multiplier = (10 - max(0, min(9, sequence))) / 10
    return round(3000 * factor * multiplier), round(250 * factor * multiplier)


def on_promotion(user: UserDB, old_path: PathDB, new_path: PathDB, old_seq_id: int, now: datetime, affinity: int, sequence: int):
    user.madness_protected_until = now + DAY
    user.madness_previous_seq_id = None
    if old_path.id != new_path.id:
        points, bonus = path_penalty(affinity, sequence)
        user.madness_points += points
        user.madness_bonus += bonus
        user.madness_previous_seq_id = old_seq_id


def reset_growth(user: UserDB):
    user.madness_bonus = 0
    user.madness_previous_seq_id = None
    user.madness_protected_until = None


def madness_info(user: UserDB) -> MadnessInfo:
    rule = RULES[user.beyonder.seq_number if user.beyonder else None]
    bonus = user.madness_bonus if user.beyonder else 0
    stage = STAGES.get(stage_level(user.madness_points, rule.threshold))
    return MadnessInfo(
        stage=stage.name if stage else None,
        effects=[stage.effect] if stage else [],
        points=user.madness_points,
        threshold=rule.threshold,
        daily_growth=rule.growth + bonus,
        daily_bonus=bonus,
        daily_calming=rule.calming,
        meditation_price=MEDITATION_PRICE,
        protected_until=user.madness_protected_until,
    )


def apply_day(user: UserDB, tick: datetime, rates: tuple[int, int]) -> bool:
    state = madness_info(user)
    growth, calming = rates
    user.madness_points = max(0, state.points + growth - calming)
    if state.threshold is None:
        return False
    if state.protected_until and tick < state.protected_until.astimezone(UTC):
        return False
    user.madness_protected_until = None
    if user.madness_points < state.threshold:
        user.madness_previous_seq_id = None
    return True
