import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from zipfile import ZipFile

from app.logging.files import LogFiles
from app.logging.paths import LogPaths


EVENT_TYPES = {
    'ORGAN CREATE': 'organ_created',
    'ORGAN LOGIN': 'member_joined',
    'ORGAN EXIT': 'member_left',
    'ORGAN KICK': 'member_kicked',
    'ORGAN RANK': 'rank_changed',
    'ORGAN TITUL': 'title_changed',
    'ORGAN SETTING': 'settings_changed',
}


def parse_time(value: str) -> datetime:
    result = datetime.fromisoformat(value)
    if result.utcoffset() is None:
        raise ValueError('Укажите часовой пояс')
    return result.astimezone(UTC)


def internal_id(value: object) -> int | None:
    if isinstance(value, str) and value.isascii() and value.isdecimal() and len(value) <= 10:
        value = int(value)
    return value if type(value) is int and 0 < value <= 2_147_483_647 else None


def parse_event(line: bytes, *, only_organ_id: int) -> dict | None:
    record = json.loads(line)['record']
    level = record['level']['name']
    if level not in EVENT_TYPES:
        return None

    extra = record['extra']
    organ_id = internal_id(extra['organ_id'])
    if organ_id != only_organ_id:
        return None
    occurred_at = parse_time(record['time']['repr'])
    organ_name = extra['organ_name']
    if organ_id is None or not isinstance(organ_name, str) or not 1 <= len(organ_name) <= 50 or '\0' in organ_name:
        raise ValueError('Некорректная организация')

    event_type = EVENT_TYPES[level]
    actor = internal_id(extra.get('user_id'))
    target = internal_id(extra.get('purpose_user_id'))
    details = {'source': 'legacy_log'}
    if level in ('ORGAN CREATE', 'ORGAN LOGIN', 'ORGAN EXIT'):
        target = actor
    elif level == 'ORGAN SETTING':
        target = None

    if level in ('ORGAN EXIT', 'ORGAN KICK', 'ORGAN RANK'):
        old_rank = extra['old_rank']
        if type(old_rank) is not int:
            raise ValueError('Некорректный ранг')
        details['old_rank'] = old_rank
    if level == 'ORGAN RANK':
        new_rank = extra['new_rank']
        if type(new_rank) is not int:
            raise ValueError('Некорректный ранг')
        if new_rank == old_rank:
            return None
        if old_rank == 0:
            # The first rank entry during a leadership transfer can name the incoming leader.
            target = None
        details['new_rank'] = new_rank
    elif level == 'ORGAN TITUL':
        old_title, new_title = extra.get('old_titul'), extra.get('new_titul')
        if any(value is not None and (not isinstance(value, str) or '\0' in value) for value in (old_title, new_title)):
            raise ValueError('Некорректный титул')
        if old_title == new_title:
            return None
        details.update(old_title=old_title, new_title=new_title)
    elif level == 'ORGAN SETTING':
        old_setting = extra['old_setting']
        if 'new_setting' in extra:
            new_setting = extra['new_setting']
            tags = sorted(key for key in old_setting.keys() | new_setting.keys()
                          if old_setting.get(key) != new_setting.get(key) and '\0' not in key)
            if not tags:
                return None
            details['changed_tags'] = tags
        else:
            event_type = 'settings_reset'

    event = {
        'organ_id': organ_id, 'organ_name': organ_name, 'event_type': event_type,
        'occurred_at': occurred_at.isoformat(), 'actor_user_id': actor, 'target_user_id': target,
        'owner_only': level == 'ORGAN SETTING', 'details': details,
    }
    fingerprint = json.dumps(event | {'request_id': extra.get('request_id')}, sort_keys=True, ensure_ascii=False)
    return event | {
        'occurred_at': occurred_at,
        'legacy_log_key': hashlib.sha256(fingerprint.encode()).hexdigest(),
    }


def _records():
    files = LogFiles.get_by_type('organ')
    directory = Path(LogPaths.organ)
    if directory.resolve() == Path(LogPaths.logs).resolve() / directory.relative_to(LogPaths.logs):
        files += sorted(file for file in directory.glob('*.log.zip') if file.is_file() and not file.is_symlink())
    for file in files:
        if file.name.split('_', 1)[0].upper() not in EVENT_TYPES:
            continue
        if file.suffix == '.zip':
            with ZipFile(file) as archive:
                for member in archive.infolist():
                    if not member.is_dir() and Path(member.filename).suffix == '.log':
                        with archive.open(member) as stream:
                            yield from stream
        else:
            with file.open('rb') as stream:
                yield from stream


def read_organ_logs(organ_id: int, before: datetime | None) -> list[dict]:
    events = {}
    for line in _records():
        try:
            event = parse_event(line, only_organ_id=organ_id)
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
            continue
        if event is not None and (before is None or event['occurred_at'] < before):
            events[event['legacy_log_key']] = event
    return list(events.values())
