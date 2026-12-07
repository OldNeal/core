from datetime import UTC, datetime
from json import dumps
from uuid import UUID

from app.redis.base import BaseStore
from app.validate.api.organ import OrganApplication, OrganInvitation, OrganInvitationScope


class OrganAdmissionStore[Record: (OrganInvitation, OrganApplication)](BaseStore):
    _model: type[Record]
    _prefix: str
    _id_field: str
    _user_field: str
    _outgoing_field: str

    def _key(self, record_id: UUID | str) -> str:
        return f'{self._prefix}:{record_id}'

    def _pending_key(self, record: Record) -> str:
        return f'{self._prefix}:pending:{record.organ_id}:{getattr(record, self._user_field)}'

    async def get(self, record_id: UUID) -> Record | None:
        data = await self.client.get(self._key(record_id))
        return self._model.model_validate_json(data) if data else None

    async def list_pending(self, scope: OrganInvitationScope, subject_id: int) -> list[Record]:
        pattern, field = {
            'incoming': (f'*:{subject_id}', self._user_field),
            'outgoing': ('*:*', self._outgoing_field),
            'organization': (f'{subject_id}:*', 'organ_id'),
        }[scope]
        records: dict[UUID, Record] = {}
        cursor = 0
        while True:
            cursor, keys = await self.client.scan(cursor, match=f'{self._prefix}:pending:{pattern}', count=200)
            if keys:
                record_ids = await self.client.mget(keys)
                record_keys = [self._key(record_id) for record_id in record_ids if record_id]
                if record_keys:
                    for data in await self.client.mget(record_keys):
                        if data is None:
                            continue
                        record = self._model.model_validate_json(data)
                        if getattr(record, field) == subject_id:
                            records[getattr(record, self._id_field)] = record
            if cursor == 0:
                break

        now = datetime.now(UTC)
        return sorted(
            (record for record in records.values() if record.expires_at > now),
            key=lambda record: (record.expires_at, getattr(record, self._id_field)),
        )

    async def create(
        self, record: Record, *, notifications: dict[str, dict[str, str | int]] | None = None,
    ) -> bool:
        if record.expires_at <= datetime.now(UTC):
            return False
        record_id = getattr(record, self._id_field)
        notifications = notifications or {}
        payloads = [dumps({field: str(value) for field, value in payload.items()}) for payload in notifications.values()]
        return bool(await self.client.eval(
            """
            if redis.call('EXISTS', KEYS[1], KEYS[2]) > 0 then return 0 end
            redis.call('SET', KEYS[1], ARGV[1], 'PXAT', ARGV[3])
            redis.call('SET', KEYS[2], ARGV[2], 'PXAT', ARGV[3])
            for i = 3, #KEYS do
                local fields = {}
                for field, value in pairs(cjson.decode(ARGV[i + 1])) do
                    table.insert(fields, field)
                    table.insert(fields, value)
                end
                redis.call('HSET', KEYS[i], unpack(fields))
                redis.call('PEXPIREAT', KEYS[i], ARGV[3])
            end
            return 1
            """,
            2 + len(notifications), self._key(record_id), self._pending_key(record), *notifications,
            record.model_dump_json(), str(record_id), int(record.expires_at.timestamp() * 1000), *payloads,
        ))

    async def delete(self, record: Record, *, notification_keys: tuple[str, ...] = ()) -> bool:
        record_id = getattr(record, self._id_field)
        return bool(await self.client.eval(
            """
            if redis.call('GET', KEYS[2]) == ARGV[1] then redis.call('DEL', KEYS[2]) end
            local deleted = redis.call('DEL', KEYS[1])
            for i = 3, #KEYS do redis.call('DEL', KEYS[i]) end
            return deleted
            """,
            2 + len(notification_keys), self._key(record_id), self._pending_key(record),
            *notification_keys, str(record_id),
        ))


class OrganInvitationStore(OrganAdmissionStore[OrganInvitation]):
    _model = OrganInvitation
    _prefix = 'organ:invitation'
    _id_field = 'invitation_id'
    _user_field = 'recipient_user_id'
    _outgoing_field = 'inviter_user_id'


class OrganApplicationStore(OrganAdmissionStore[OrganApplication]):
    _model = OrganApplication
    _prefix = 'organ:application'
    _id_field = 'application_id'
    _user_field = 'applicant_user_id'
    _outgoing_field = 'applicant_user_id'
