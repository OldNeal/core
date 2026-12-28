"""Transactional effect framework. Call apply_action inside the action transaction."""
from datetime import date, datetime, timedelta, timezone
from collections import defaultdict
from math import ceil, isfinite
from types import SimpleNamespace
from fastapi import HTTPException
from app.db.dao.buff import BuffDAO
from app.db.models.buff import BuffActionDB, BuffGrantDB
from app.db.models.main import ChatDB, DsServerDB, UserDB
from app.db.models.organ import OrganDB
from app.exception.base import UserDontFind
from app.exception.organ import DontMemberError
from app.logic.buff_catalog import ANSWER_REWARD_ACTION, BuffDefinition, CATALOG, MAX_POINTS
from app.validate.api.buff import BuffGrantInput

NEW_YEAR_START = datetime(2026, 12, 28, tzinfo=timezone.utc)
NEW_YEAR_END = datetime(2027, 1, 12, tzinfo=timezone.utc)
NEW_YEAR_EFFECTS = {
    'new_year_message': ('activity_message', 5),
    'new_year_voice': ('activity_voice', 2.5),
    'new_year_answer': ('question_answer', 50),
    'new_year_limit': ('activity_limit', 600),
}
NEW_YEAR_DISPLAY = {
    'new_year_message': ('📬 Снежная переписка',
                         'Увеличивает награду за каждое сообщение на 50% от базовой.',
                         'За сообщение', '+{value:g} очков за сообщение'),
    'new_year_voice': ('🥂 Праздничные посиделки',
                       'Увеличивает награду за голосовую активность на 50% от базовой.',
                       'За минуту голосовой активности', '+{value:g} очков за минуту'),
    'new_year_answer': ('🔮 Морозное прозрение',
                        'Увеличивает награду за правильный ответ на 50% от базовой.',
                        'За правильный ответ', '+{value:g} очков за ответ'),
    'new_year_limit': ('🧰 Новогодний резерв',
                       'Увеличивает базовый суточный лимит наград за сообщения и голос на 50%.',
                       'Суточный лимит активности', '+{value:g} очков к лимиту'),
}
for _key, (_action, _magnitude) in NEW_YEAR_EFFECTS.items():
    _name, _description, _condition, _bonus_text = NEW_YEAR_DISPLAY[_key]
    CATALOG[_key] = BuffDefinition(
        key=_key, name=_name, description=_description,
        kind='buff', bonus=_bonus_text, action=_action,
        condition=_condition, system_source='new_year_2027',
        default_magnitude=_magnitude, scopes=('global',),
    )


def now():
    return datetime.now(timezone.utc)


def as_utc(value: datetime) -> datetime:
    # SQLite drops the offset on reading timezone-aware columns.
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def status(grant, at=None):
    at = at or now()
    if grant.revoked_at is not None:
        return 'revoked'
    if grant.expires_at is not None and as_utc(grant.expires_at) <= at:
        return 'expired'
    if grant.remaining_uses is not None and grant.remaining_uses <= 0:
        return 'exhausted'
    return 'active'


def _bonus(definition, magnitude):
    if definition.bonus_formatter is not None:
        return definition.bonus_formatter(magnitude)
    return definition.bonus.format(value=magnitude)


LEADERBOARD_REASONS = {
    'orgs': 'активность организации', 'org_members': 'число участников организации',
    'streak': 'серия активности', 'authors': 'авторы недели',
    'questions': 'сложность вопроса', 'quiz_rating': 'рейтинг викторины',
    'messages': 'количество сообщений', 'message_points': 'очки за сообщения',
    'answer_points': 'очки за ответы', 'question_author_points': 'очки за авторство вопросов',
    'total_points': 'всего очков активности', 'questions_created': 'созданные вопросы',
    'answers_overall.total': 'количество ответов', 'answers_overall.correct': 'правильные ответы',
    'answers_overall.incorrect': 'неправильные ответы',
    'answers_overall.longest_streak': 'рекорд серии правильных ответов',
    'longest_activity_streak': 'рекорд серии активности',
    'achievement_points_earned': 'очки достижений', 'activity_points': 'текущие очки действия',
}


def source_description(source):
    parts = source.split(':')
    if len(parts) == 4 and parts[0] == 'weekly-leaderboard':
        try:
            week = date.fromisoformat(parts[1])
            if not parts[3].isdigit():
                raise ValueError
        except ValueError:
            return 'Награда еженедельного рейтинга'
        reason = LEADERBOARD_REASONS.get(parts[2], 'рейтинг')
        question = f' (вопрос №{parts[3]})' if parts[2] == 'questions' else ''
        return f'Награда рейтинга: {reason}{question} · неделя с {week:%d.%m.%Y}'
    if parts[0] == 'item':
        return 'Использование предмета'
    if parts[0] == 'item-mode':
        return 'Режим предмета'
    if parts[0] == 'promocode':
        return 'Активация промокода'
    return source


def activity_effect_amount(base, values):
    adjustment = sum(value if CATALOG[key].kind == 'buff' else -value
                     for key, value in values.items())
    amount = max(0, base + adjustment)
    return int(amount) if amount % 1 == 0 else amount


class BuffEngine:
    def __init__(self, session):
        self.session = session
        self.dao = BuffDAO(session)

    @staticmethod
    def validate_definition(data: BuffGrantInput):
        definition = CATALOG.get(data.definition)
        if definition is None:
            raise HTTPException(404, 'Неизвестный эффект')
        if definition.system_source is not None:
            raise HTTPException(403, 'Системным эффектом нельзя управлять вручную')
        if definition.scopes is not None and data.scope not in definition.scopes:
            raise HTTPException(422, 'Эффект недоступен для этого типа получателя')
        magnitude = data.magnitude if data.magnitude is not None else definition.default_magnitude
        if definition.action in ('question_answer', 'activity_message', 'activity_voice', 'activity_limit', 'madness_modifier', 'meditation', 'madness_growth_reduction') and not (1 <= magnitude <= MAX_POINTS and magnitude % 1 == 0):
            raise HTTPException(422, f'Укажите целое число очков от 1 до {MAX_POINTS}')
        if definition.action == 'activity_limit' and data.uses is not None:
            raise HTTPException(422, 'Для эффекта лимита нельзя указать число применений; задайте срок')
        return definition, magnitude

    async def grant(self, data: BuffGrantInput, actor_id=None, quantity: int = 1):
        definition, magnitude = self.validate_definition(data)
        models = {'personal': UserDB, 'organization': OrganDB, 'chat': ChatDB, 'server': DsServerDB}
        if data.scope != 'global' and await self.session.get(models[data.scope], data.target_id) is None:
            raise HTTPException(404, 'Получатель эффекта не найден')
        await self.dao.lock('buff:' + data.definition)
        rows = await self.dao.source_grants(data)
        at = now()
        active = [r for r in rows if status(r, at) == 'active']
        if quantity < 1:
            raise ValueError('Количество должно быть положительным')
        limit = definition.max_active_per_source
        if limit is not None and len(active) + quantity > limit:
            raise HTTPException(409, f'Превышен лимит одновременных усилений: {limit}')
        if quantity > 1 and definition.same_source not in ('add', 'extend'):
            raise HTTPException(409, 'Этот эффект можно выдать только по одному')
        expires = at + timedelta(seconds=data.duration_seconds) if data.duration_seconds else None
        uses = data.uses
        if active:
            policy = definition.same_source
            if policy == 'reject':
                raise HTTPException(409, 'Эффект из этого источника уже действует')
            if policy in ('refresh', 'extend'):
                previous = active[-1]
                if policy == 'extend':
                    if previous.expires_at is None or expires is None:
                        expires = None
                    else:
                        try:
                            expires = as_utc(previous.expires_at) + timedelta(seconds=data.duration_seconds)
                        except OverflowError as exc:
                            raise HTTPException(422, 'Срок эффекта слишком велик') from exc
                    if previous.remaining_uses is None or uses is None:
                        uses = None
                    else:
                        uses += previous.remaining_uses
                for row in active:
                    row.revoked_at = at
            elif policy == 'strongest':
                # Preserve all sources in history, keeping only the strongest active.
                strongest = max(active, key=lambda x: abs(x.magnitude))
                if abs(strongest.magnitude) >= abs(magnitude):
                    raise HTTPException(409, 'Уже действует такой же или более сильный эффект')
                for row in active:
                    row.revoked_at = at
        if quantity > 1 and definition.same_source == 'extend':
            if expires is not None:
                try:
                    expires += timedelta(seconds=data.duration_seconds * (quantity - 1))
                except OverflowError as exc:
                    raise HTTPException(422, 'Срок эффекта слишком велик') from exc
            if uses is not None:
                uses += data.uses * (quantity - 1)
            quantity = 1
        if uses is not None and uses > 2_147_483_647:
            raise HTTPException(422, 'Слишком большое число применений')
        if quantity > 1000:
            raise HTTPException(422, 'За один раз можно выдать до 1000 эффектов')
        for _ in range(quantity):
            row = BuffGrantDB(definition=data.definition, scope=data.scope, target_id=data.target_id,
                              source=data.source, magnitude=magnitude, expires_at=expires,
                              remaining_uses=uses, actor_id=actor_id)
            self.session.add(row)
        await self.session.flush()
        return row

    async def revoke(self, grant_id, *, item_mode=False):
        row = await self.session.get(BuffGrantDB, grant_id, with_for_update=True)
        if row is None:
            raise HTTPException(404, 'Эффект не найден')
        if row.source.startswith('item-mode:') and not item_mode:
            raise HTTPException(403, 'Выключите режим через действие предмета')
        definition = CATALOG.get(row.definition)
        if definition is not None and definition.system_source is not None:
            raise HTTPException(403, 'Системным эффектом нельзя управлять вручную')
        if status(row) == 'active':
            row.revoked_at = now()
        return row

    async def sync_system(self, user_id: int, key: str, magnitude: float | None):
        """Synchronize a personal system effect in the caller's transaction."""
        definition = CATALOG.get(key)
        if definition is None or definition.system_source is None:
            raise ValueError('Неизвестный системный эффект')
        if magnitude is not None and not isfinite(magnitude):
            raise ValueError('Величина эффекта должна быть конечной')
        if await self.session.get(UserDB, user_id) is None:
            raise UserDontFind()
        await self.dao.lock(f'buff-system:{key}:{user_id}')
        data = SimpleNamespace(definition=key, scope='personal', target_id=user_id,
                               source=definition.system_source)
        rows = await self.dao.source_grants(data)
        at = now()
        active = [row for row in rows if status(row, at) == 'active']
        if (magnitude is not None and len(active) == 1 and active[0].magnitude == magnitude
                and active[0].expires_at is None and active[0].remaining_uses is None):
            return active[0]
        for row in active:
            row.revoked_at = at
        if magnitude is None:
            return None
        row = BuffGrantDB(definition=key, scope='personal', target_id=user_id,
                          source=definition.system_source, magnitude=magnitude,
                          expires_at=None, remaining_uses=None, actor_id=None)
        self.session.add(row)
        await self.session.flush()
        return row

    async def _context(self, user_id, chat_id, server_id):
        if chat_id is not None and server_id is not None:
            raise HTTPException(422, 'Укажите только один контекст чата')
        user = await self.session.get(UserDB, user_id)
        if user is None:
            raise UserDontFind()
        beyonder = user.beyonder
        sequence = beyonder.seq_number if beyonder and (beyonder.seq or beyonder.ga_id) else None
        return {
            'user_id': user_id, 'organ_id': user.member.organ_id if user.member else None,
            'chat_id': chat_id, 'server_id': server_id, 'sequence': sequence,
        }

    async def relevant(self, player, history=False, lock=False):
        at = now()
        rows = list(await self.dao.relevant(player, CATALOG, at, history))
        if not history and NEW_YEAR_START <= at < NEW_YEAR_END:
            rows.extend(SimpleNamespace(
                id=-index, definition=key, scope='global', target_id=None,
                source='new_year_2027', magnitude=magnitude, expires_at=NEW_YEAR_END,
                remaining_uses=None, revoked_at=None,
            ) for index, (key, (_, magnitude)) in enumerate(NEW_YEAR_EFFECTS.items(), 1))
        if lock:
            # Only personal grants can carry uses. Shared grants are read-only here.
            personal_ids = [r.id for r in rows if r.remaining_uses is not None]
            if personal_ids:
                locked = await self.dao.lock_grants(personal_ids)
                by_id = {r.id: r for r in locked}
                rows = [by_id.get(r.id, r) for r in rows]
                at = now()
                rows = [row for row in rows if status(row, at) == 'active']
        return rows

    @staticmethod
    def aggregate(rows, context):
        grouped = defaultdict(list)
        for row in rows:
            definition = CATALOG[row.definition]
            if definition.action is not None and definition.action != context.get('action'):
                continue
            if definition.predicate and not definition.predicate(context):
                continue
            grouped[row.definition].append(row)
        values, used = {}, {}
        for key, group in grouped.items():
            definition = CATALOG[key]
            by_source = defaultdict(list)
            for row in group:
                by_source[(row.scope, row.target_id, row.source)].append(row)
            source_groups = list(by_source.values())
            if definition.across_sources == 'strongest':
                source_groups = [max(source_groups, key=lambda g: abs(sum(r.magnitude for r in g)))]
            elif definition.across_sources == 'reject':
                source_groups = [min(source_groups, key=lambda g: g[0].id)]
            value, contributors = 0, []
            for row in (r for group in source_groups for r in group):
                new_value = value + row.magnitude
                if definition.cap is not None:
                    new_value = max(-definition.cap, min(definition.cap, new_value))
                if new_value != value:
                    contributors.append(row)
                value = new_value
            values[key] = value
            used[key] = contributors
        return values, used

    async def run_once(self, user_id, action_id, action, request, callback):
        """Store the successful response in the same transaction as the mutation."""
        if not action_id or len(action_id) > 200 or not action or len(action) > 100:
            raise ValueError('Некорректный идентификатор действия')
        await self.dao.lock(f'buff-action:{user_id}:{action_id}')
        existing = await self.dao.action(user_id, action_id)
        if existing:
            if existing.action != action or existing.request != request:
                raise HTTPException(409, 'Идентификатор действия уже использован для другого действия')
            return existing.result
        result = await callback()
        self.session.add(BuffActionDB(user_id=user_id, action_id=action_id, action=action, request=request, result=result))
        await self.session.flush()
        return result

    async def apply_action(self, user_id, action_id, action, callback, *, chat_id=None, server_id=None, context=None):
        """Применить эффекты в транзакции игрового действия.

        callback получает словарь {код эффекта: величина} и возвращает
        (результат в формате JSON, коды реально применённых эффектов).
        Повторяй action_id при повторе запроса. Для разных действий одного
        игрока используй разные ID. Фиксация и откат остаются у вызывающего
        кода. Внешние уведомления отправляй после фиксации транзакции.
        """
        request = {'chat_id': chat_id, 'server_id': server_id, 'context': context or {}}

        async def apply():
            return await self._apply(user_id, action, callback, chat_id, server_id, context)

        return await self.run_once(user_id, action_id, action, request, apply)

    async def _apply(self, user_id, action, callback, chat_id, server_id, context):
        player = await self._context(user_id, chat_id, server_id)
        rows = await self.relevant(player, lock=True)
        values, used = self.aggregate(rows, {**(context or {}), **player, 'action': action})
        result, applied = await callback(values)
        unknown = set(applied) - values.keys()
        if unknown:
            raise ValueError('Callback reported an effect that was not offered')
        for key in set(applied):
            for row in used[key]:
                if row.remaining_uses is not None:
                    row.remaining_uses -= 1
        return result

    async def activity_amount(self, user_id: int, action: str, base: int, *, chat_id=None, server_id=None) -> int:
        player = await self._context(user_id, chat_id, server_id)
        rows = await self.relevant(player)
        values, _ = self.aggregate(rows, {**player, 'action': action})
        return activity_effect_amount(base, values)

    async def activity_limit(self, user_id: int, base: int) -> int:
        return await self.activity_amount(user_id, 'activity_limit', base)

    async def list_user(self, user_id, chat_id, server_id, history, page, per_page, definition=None):
        player = await self._context(user_id, chat_id, server_id)
        rows = await self.relevant(player, history=history)
        return self._list_rows(rows, player, history, page, per_page, definition)

    async def list_organ(self, user_id, history, page, per_page):
        player = await self._context(user_id, None, None)
        if player['organ_id'] is None:
            raise DontMemberError()
        rows = await self.relevant(player, history=history)
        rows = [row for row in rows if row.scope == 'organization' and row.target_id == player['organ_id']]
        return self._list_rows(rows, player, history, page, per_page)

    def _list_rows(self, rows, player, history, page, per_page, definition=None):
        groups = defaultdict(list)
        for row in rows:
            if definition is None or row.definition == definition:
                groups[row.definition].append(row)
        items = []
        start = page * per_page
        for key, sources in list(groups.items())[start:start + per_page]:
            definition = CATALOG[key]
            bonus = 'Завершён'
            states = {row.id: status(row) for row in sources}
            if not history:
                values, used = self.aggregate(sources, {**player, 'action': definition.action})
                if key in values:
                    bonus = _bonus(definition, values[key])
                    contributors = {row.id for row in used[key]}
                    states = {row.id: 'active' if row.id in contributors else 'dormant' for row in sources}
                else:
                    bonus = 'Условие не выполнено'
                    states = {row.id: 'conditional' for row in sources}
            items.append({
                'definition': key, 'name': definition.name, 'description': definition.description,
                'kind': definition.kind, 'condition': definition.condition, 'bonus': bonus,
                'sources': [{
                    'scope': 'system' if definition.system_source else ('chat' if row.scope == 'server' else row.scope),
                    'source': row.source, 'source_description': source_description(row.source),
                    'bonus': _bonus(definition, row.magnitude),
                    'expires_at': as_utc(row.expires_at) if row.expires_at else None,
                    'remaining_uses': row.remaining_uses,
                    'status': states[row.id],
                } for row in sources],
            })
        return {'page': page, 'pages': ceil(len(groups) / per_page), 'items': items}
