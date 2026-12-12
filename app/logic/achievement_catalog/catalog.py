import json
from collections import defaultdict
from dataclasses import replace
from pathlib import Path

from .base import Achievement, AchievementRarity, ResourceReward


with Path(__file__).with_name('metadata.json').open(encoding='utf-8') as metadata_file:
    _METADATA = json.load(metadata_file)

RARITY_POINTS = {rarity: _METADATA['rarities'][rarity] for rarity in AchievementRarity}
def rarity_rewards(rarity: AchievementRarity) -> tuple[ResourceReward, ...]:
    return tuple(ResourceReward(**reward) for reward in _METADATA['rarity_rewards'].get(rarity, []))


def _load_catalog() -> tuple[Achievement, ...]:
    catalog = []
    codes = set()
    for series in _METADATA['series']:
        for position, level in enumerate(series['levels'], 1):
            code = level['code']
            if code in codes:
                raise ValueError(f'Повторяющийся код достижения: {code}')
            codes.add(code)
            rarity = AchievementRarity(level['rarity'])
            threshold = level['threshold']
            reward = level.get('resource_reward')
            catalog.append(Achievement(
                code=code,
                metric=series['metric'],
                threshold=threshold,
                name=f"{series['name']} {position}",
                description=series['description'].format(n=threshold),
                rarity=rarity,
                points=RARITY_POINTS[rarity],
                resource_reward=ResourceReward(**reward) if reward is not None else None,
                emodzi=series['emodzi'],
                custom_emodzi_id=level.get('custom_emodzi_id', series.get('custom_emodzi_id')),
                additional_rewards=rarity_rewards(rarity),
            ))
    return tuple(catalog)


ACHIEVEMENT_CATALOG = _load_catalog()

def load_history(section: str) -> tuple[Achievement, ...]:
    result = []
    for data in _METADATA[section]:
        rarity = AchievementRarity(data['rarity'])
        result.append(Achievement(
            code=data['code'], metric=f"history.{data['code']}", threshold=1,
            name=data['name'], description=data['description'], rarity=rarity,
            points=RARITY_POINTS[rarity], emodzi=data['emodzi'],
            custom_emodzi_id=data.get('custom_emodzi_id', _METADATA.get('custom_emodzi_ids', {}).get(data['code'])),
            additional_rewards=(
                tuple(ResourceReward(**reward) for reward in data['additional_rewards'])
                if 'additional_rewards' in data else rarity_rewards(rarity)
            ),
        ))
    return tuple(result)


HISTORY_ACHIEVEMENTS = load_history('history_achievements')
PERSONAL_ADVANCEMENT_ACHIEVEMENTS = load_history('personal_advancement_achievements')
ACHIEVEMENT_CATALOG += HISTORY_ACHIEVEMENTS + PERSONAL_ADVANCEMENT_ACHIEVEMENTS


def first_in_group(template: Achievement, group_id: int, name: str, emodzi: str | None,
                   custom_emodzi_id: str | None, *, description: str) -> Achievement:
    return replace(
        template, code=f'{template.code}_{group_id}', metric=f'{template.metric}_{group_id}',
        name=f'{template.name} · {name}', emodzi=emodzi or template.emodzi,
        custom_emodzi_id=custom_emodzi_id,
        description=description,
    )


def scoped_history_achievements(paths, ancients):
    by_code = {entry.code: entry for entry in HISTORY_ACHIEVEMENTS}
    path_template = _METADATA['history_templates']['path']
    ancient_template = _METADATA['history_templates']['ancient']
    zero = by_code[path_template['base_code']]
    ga = by_code[ancient_template['base_code']]
    return (
        {path.id: first_in_group(
            zero, path.id, path.name, path.emodzi, path.custom_emodzi_id,
            description=path_template['description'].format(name=path.name),
         )
         for path in paths if path.god is not None},
        {ancient.id: first_in_group(
            ga, ancient.id, ancient.name, ancient.emodzi, ancient.custom_emodzi_id,
            description=ancient_template['description'].format(name=ancient.name),
         )
         for ancient in ancients},
    )

_by_metric: dict[str, list[Achievement]] = defaultdict(list)
for entry in ACHIEVEMENT_CATALOG:
    if not entry.metric.startswith('history.') and entry.metric != 'achievement_points_earned':
        _by_metric[entry.metric].append(entry)
ACHIEVEMENTS_BY_METRIC = {metric: tuple(entries) for metric, entries in _by_metric.items()}
