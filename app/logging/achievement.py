import json
from datetime import UTC, datetime
from pathlib import Path
from zipfile import ZipFile

from app.logging.files import LogFiles
from app.logging.paths import LogPaths


MESSAGE_REWARD = 'награда за сообщения'
ANSWER_REWARD = 'награда за правильный ответ на вопрос'
QUESTION_AUTHOR_REWARD = 'награда за правильные ответы на ваши вопросы'
REWARD_FIELDS = {
    MESSAGE_REWARD: 'message_points',
    ANSWER_REWARD: 'answer_points',
    QUESTION_AUTHOR_REWARD: 'question_author_points',
}


def _log_lines(category: str, prefix: str):
    directory = Path(LogPaths.categories[category])
    if directory.resolve() != Path(LogPaths.logs).resolve() / directory.relative_to(LogPaths.logs):
        return
    for file in LogFiles.get_by_type(category):
        if file.name.startswith(prefix):
            with file.open('rb') as stream:
                yield from stream
    for file in sorted(directory.glob(f'{prefix}*.log.zip')):
        if file.is_symlink() or not file.is_file():
            continue
        with ZipFile(file) as archive:
            for member in archive.infolist():
                if not member.is_dir() and Path(member.filename).suffix == '.log':
                    with archive.open(member) as stream:
                        yield from stream


def _correct_answers_by_request() -> dict[tuple[int, str], set[int]]:
    answers = {}
    for line in _log_lines('question', 'question answer_'):
        try:
            record = json.loads(line)['record']
            extra = record['extra']
            if record['level']['name'] == 'QUESTION ANSWER' and extra['is_correct'] is True:
                key = (int(extra['user_id']), extra['request_id'])
                if key[1]:
                    answers.setdefault(key, set()).add(int(extra['question_id']))
        except (KeyError, TypeError, ValueError):
            continue
    return answers


def read_historical_rewards(user_id: int, authored_question_ids: set[int]) -> list[tuple[datetime, str, int]]:
    rewards = []
    seen = set()
    correct_answers = None
    for line in _log_lines('activtiy', 'get activity points_'):
        try:
            record = json.loads(line)['record']
            if record['level']['name'] != 'GET ACTIVITY POINTS':
                continue
            extra = record['extra']
            if extra.get('achievement_tracked'):
                continue
            reason = extra['reason']
            if reason not in REWARD_FIELDS:
                continue
            if extra.get('recipient_user_id') is not None:
                matches_user = int(extra['recipient_user_id']) == user_id
            elif reason == QUESTION_AUTHOR_REWARD:
                # The legacy actor answered the question. The question's author earned these points.
                if not authored_question_ids or not extra.get('request_id') or extra.get('user_id') is None:
                    continue
                actor_id = int(extra['user_id'])
                if actor_id == user_id:
                    continue
                if correct_answers is None:
                    correct_answers = _correct_answers_by_request()
                candidates = correct_answers.get((actor_id, extra['request_id']), set())
                matches_user = len(candidates) == 1 and candidates.issubset(authored_question_ids)
            else:
                user_ids = {int(extra[key]) for key in ('user_id', 'purpose_user_id') if extra.get(key) is not None}
                matches_user = user_ids == {user_id}
            if not matches_user:
                continue
            points = int(extra['points'])
            if points <= 0:
                continue
            timestamp = record['time']['timestamp']
            occurred_at = datetime.fromtimestamp(timestamp, UTC)
            identity = (timestamp, reason, points, extra.get('all_points'), extra.get('request_id'))
            if identity not in seen:
                seen.add(identity)
                rewards.append((occurred_at, reason, points))
        except (KeyError, TypeError, ValueError, OverflowError, OSError):
            continue
    return rewards
