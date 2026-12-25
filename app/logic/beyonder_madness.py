from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from app.db.models.beyonder import PathDB
from app.db.models.main import UserDB
from app.logic.buff import BuffEngine
from app.logic.buff_catalog import CATALOG, BuffDefinition
from app.validate.api.beyonder import MadnessInfo


MEDITATION_PRICE = 100
CHECK_INTERVAL = 3
DAY = timedelta(days=1)
MADNESS = 'madness'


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
    key=MADNESS, name='Безумие', description='Стадия зависит от очков безумия и вашей Последовательности.',
    kind='debuff', bonus='{value}', bonus_formatter=describe_stage,
    system_source='Безумие', action='madness_day',
)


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


def path_penalty(affinity: int) -> tuple[int, int]:
    # Кривая даёт 15/1 при 95% и 3000/250 при 1%.
    factor = ((100 - affinity) / 99) ** 1.77
    return round(3000 * factor), round(250 * factor)


def on_promotion(user: UserDB, old_path: PathDB, new_path: PathDB, old_seq_id: int, now: datetime):
    user.madness_protected_until = now + DAY
    user.madness_previous_seq_id = None
    if old_path.id != new_path.id:
        points, bonus = path_penalty(path_affinity(old_path, new_path))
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


def apply_day(user: UserDB, tick: datetime) -> bool:
    state = madness_info(user)
    user.madness_points = max(0, state.points + state.daily_growth - state.daily_calming)
    if state.threshold is None:
        return False
    if state.protected_until and tick < state.protected_until.astimezone(UTC):
        return False
    user.madness_protected_until = None
    if user.madness_points < state.threshold:
        user.madness_previous_seq_id = None
    return True
