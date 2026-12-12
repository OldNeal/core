"""Import existing chronicles: python -m scripts.import_histories."""

import asyncio
from datetime import timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from app.api.depends.session import run_transaction_callbacks
from app.db.base import async_session_maker
from app.db.dao.models import DAO
from app.db.models.beyonder import AdvancementDB, BeyonderDB
from app.db.models.main import UserDB
from app.db.models.organ import OrganDB
from app.exception.beyonder import AdvancementAlreadyRestored
from app.logging.organ import read_organ_logs
from app.logic.beyonder import BeyonderLogic
from app.logic.seq import sequences


async def restore_path(session, current: BeyonderDB, timestamp) -> int:
    events = list(await session.scalars(
        select(AdvancementDB).where(AdvancementDB.user_id == current.user_id)
        .order_by(AdvancementDB.occurred_at.desc(), AdvancementDB.id.desc())
    ))
    latest = next((event for event in events
                   if event.new_seq_id == current.seq_id and event.new_ga_id == current.ga_id), None)
    if latest is not None:
        timestamp = latest.occurred_at
    seq = current.seq
    if current.ga_id is not None and latest and latest.old_ga_id is None and latest.old_seq:
        seq = latest.old_seq
    path = seq.path
    if path is None:
        return 0
    stages = {
        stage.number: stage for stage in await path.awaitable_attrs.sequence_datas
    }
    boundary = next((event.occurred_at for event in events
                     if event.occurred_at < timestamp and event.operation in ('kill', 'down')), None)
    number = seq.number + 1
    multiplier = 1
    if current.ga_id is not None and seq.number == 0:
        number = 0
        multiplier = await DAO(session).path.neighbor_paths(path.ga_id)
    if current.ga_id is not None and seq.number != 0:
        return 0

    count = 0
    for rank in range(number, 10):
        stage = stages.get(rank)
        if stage is None:
            break
        next_time = timestamp
        timestamp -= timedelta(days=sequences[rank].days * (multiplier if rank == 0 else 1))
        existing = next((event for event in events
                         if event.new_seq_id == stage.id and event.new_ga_id is None
                         and event.operation in ('add', 'up', 'manual')
                         and (boundary is None or event.occurred_at > boundary)
                         and event.occurred_at < next_time), None)
        if existing:
            timestamp = existing.occurred_at
        elif boundary is not None and timestamp <= boundary:
            break
        else:
            session.add(AdvancementDB(
                user_id=current.user_id, new_seq_id=stage.id,
                old_seq_id=stages[rank + 1].id if rank + 1 in stages else None,
                occurred_at=timestamp, operation='add' if rank == 9 else 'up',
                is_admin=False, manual=False, note='Расчётная дата по длительности последовательностей',
            ))
            count += 1
    return count


async def main():
    print('Начинаю импорт истории продвижений и событий организаций', flush=True)
    async with async_session_maker() as session:
        dao = DAO(session)
        print('Загружаю список игроков с невосстановленной историей', flush=True)
        user_ids = list(await session.scalars(select(UserDB.id).where(UserDB.advancement_restored.is_(False)).order_by(UserDB.id)))
        print(f'Игроков для восстановления истории продвижений: {len(user_ids)}', flush=True)
        restored = snapshots = inferred = organs = 0
        for index, user_id in enumerate(user_ids, start=1):
            try:
                result = await BeyonderLogic(session, user_id=user_id, purpose_user_id=user_id).restore_advancement()
            except AdvancementAlreadyRestored:
                continue
            restored += result.restored
            if index % 100 == 0 or index == len(user_ids):
                print(f'История продвижений: обработано {index}/{len(user_ids)} игроков', flush=True)

        print('Восстанавливаю записи по текущим состояниям игроков', flush=True)
        beyonder_rows = (await session.scalars(select(BeyonderDB))).unique()
        for index, current in enumerate(beyonder_rows, start=1):
            if current.seq_id is None or current.last_upseq is None:
                if index % 100 == 0:
                    print(f'Текущие состояния: проверено {index} записей', flush=True)
                continue
            timestamp = current.last_upseq
            if timestamp.utcoffset() is None:
                timestamp = timestamp.replace(tzinfo=ZoneInfo('Europe/Moscow'))
            existing = await session.scalar(select(AdvancementDB.id).where(
                AdvancementDB.user_id == current.user_id,
                AdvancementDB.new_seq_id == current.seq_id,
                AdvancementDB.new_ga_id == current.ga_id,
                AdvancementDB.occurred_at >= timestamp - timedelta(seconds=5),
            ).limit(1))
            if existing is None:
                session.add(AdvancementDB(user_id=current.user_id, new_seq_id=current.seq_id,
                    new_ga_id=current.ga_id, occurred_at=timestamp, operation='up',
                    is_admin=False, manual=False, note='Восстановлено по текущему состоянию'))
                snapshots += 1
            inferred += await restore_path(session, current, timestamp)
            if index % 100 == 0:
                print(f'Текущие состояния: проверено {index} записей', flush=True)
        await session.flush()

        print('Загружаю список организаций с невосстановленной хроникой', flush=True)
        organ_ids = list(await session.scalars(select(OrganDB.id).where(OrganDB.chronicle_restored.is_(False)).order_by(OrganDB.id)))
        print(f'Организаций для восстановления хроники: {len(organ_ids)}', flush=True)
        for index, organ_id in enumerate(organ_ids, start=1):
            if not await dao.organ.claim_chronicle_restore(organ_id):
                continue
            before = await dao.organ_event.first_live_event_at(organ_id)
            events = await run_in_threadpool(read_organ_logs, organ_id, before)
            for offset in range(0, len(events), 500):
                organs += await dao.organ_event.import_log_events(events[offset:offset + 500])
            if index % 25 == 0 or index == len(organ_ids):
                print(f'Хроника организаций: обработано {index}/{len(organ_ids)}', flush=True)
        print('Сохраняю восстановленные данные', flush=True)
        await session.commit()
        await run_transaction_callbacks(session, 'after_commit')
        print(f'Продвижений из логов: {restored}; по текущему состоянию: {snapshots}; '
              f'с расчётной датой: {inferred}; событий организаций: {organs}', flush=True)


if __name__ == '__main__':
    asyncio.run(main())
