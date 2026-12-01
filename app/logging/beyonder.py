import json
from datetime import UTC, datetime
from pathlib import Path
from zipfile import ZipFile

from app.logging.files import LogFiles
from app.logging.paths import LogPaths


OPERATIONS = {'DRINK': 'add', 'UPSEQ': 'up', 'DOWNSEQ': 'down', 'KILL': 'kill'}


def _records():
    files = LogFiles.get_by_type('beyonder')
    directory = Path(LogPaths.beyonder)
    if directory.resolve() == Path(LogPaths.logs).resolve() / directory.relative_to(LogPaths.logs):
        files += sorted(
            file for file in directory.glob('*.log.zip')
            if file.is_file() and not file.is_symlink()
        )

    for file in files:
        if file.name.split('_', 1)[0].upper() not in OPERATIONS:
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


def read_advancement_logs(user_id: int, admins: set[int] | list[int]) -> list[dict]:
    events = {}
    for line in _records():
        try:
            record = json.loads(line)['record']
            operation = OPERATIONS.get(record['level']['name'])
            if operation is None:
                continue
            extra = record['extra']
            actor_id = int(extra['user_id']) if extra.get('user_id') is not None else None
            target_id = extra.get('purpose_user_id')
            if (int(target_id) if target_id is not None else actor_id) != user_id:
                continue

            old_seq_id = None if operation == 'add' else int(extra['old_seq_id'])
            old_number = None if operation == 'add' else int(extra['old_seq'])
            if operation == 'kill' or (operation == 'down' and extra.get('new_seq_id') is None):
                new_seq_id = new_number = None
                if operation == 'down' and int(extra['new_seq']) != 10:
                    continue
            else:
                prefix = '' if operation == 'add' else 'new_'
                new_seq_id = int(extra[prefix + 'seq_id'])
                new_number = int(extra[prefix + 'seq'])

            occurred_at = datetime.fromtimestamp(record['time']['timestamp'], UTC)
            admin_flag = str(extra.get('is_admin', '')).lower() in {'true', '1', 'yes', 'on', 't', 'y'}
            key = (occurred_at, operation, old_seq_id, new_seq_id)
            events[key] = {
                'user_id': user_id,
                'occurred_at': occurred_at,
                'operation': operation,
                'old_seq_id': old_seq_id,
                'new_seq_id': new_seq_id,
                'old_is_ga': old_number == -1,
                'new_is_ga': new_number == -1,
                'is_admin': actor_id in admins and admin_flag,
                'manual': False,
            }
        except (KeyError, TypeError, ValueError, OverflowError, OSError):
            continue
    return sorted(events.values(), key=lambda event: event['occurred_at'])
