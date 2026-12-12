import asyncio
import json
import sys
import uuid
from pathlib import Path
from typing import Any, Awaitable, Callable

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.db.dao.models import DAO
from app.db.decor import connection
from app.db.models.beyonder import GreatAncientDB, PathDB, SequenceDB

DATA_DIR = PROJECT_ROOT / 'bd_data'
GAS_JSON = DATA_DIR / 'gas.json'
PATHS_JSON = DATA_DIR / 'paths.json'
SEQUENCES_JSON = DATA_DIR / 'seqs.json'


class WikiData(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)


class GreatAncientData(WikiData):
    name: str = Field(min_length=1)
    group: str = Field(min_length=1)
    hash: str | None = None
    emodzi: str | None = None
    custom_emodzi_id: str | None = None


class PathData(WikiData):
    name: str = Field(min_length=1)
    hash: str | None = None
    emodzi: str | None = None
    custom_emodzi_id: str | None = None
    rsp_factor: int | None = Field(default=None, alias='_rsp_factor')
    ga_hash: str | None = None
    ga_name: str | None = None


class SequenceData(WikiData):
    number: int
    name: str = Field(min_length=1)
    hash: str | None = None
    rsp_factor: int | None = Field(default=None, alias='_rsp_factor')
    path_hash: str | None = None
    path_name: str | None = None


GreatAncientDataList = TypeAdapter(list[GreatAncientData])
PathDataList = TypeAdapter(list[PathData])
SequenceDataList = TypeAdapter(list[SequenceData])


def _read_json(filename: str | Path, adapter: TypeAdapter) -> list[BaseModel]:
    path = Path(filename)
    return adapter.validate_json(path.read_text(encoding='utf-8'))


def _write_json(filename: str | Path, data: list[BaseModel]) -> None:
    path = Path(filename)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            [item.model_dump(by_alias=True, exclude_none=False) for item in data],
            ensure_ascii=False,
            indent=4,
        ),
        encoding='utf-8',
    )


def _model_values(data: BaseModel, *, exclude: set[str] | None = None) -> dict[str, Any]:
    return data.model_dump(
        by_alias=True,
        exclude_unset=True,
        exclude=exclude or set(),
    )


def _new_hash(used_hashes: set[str]) -> str:
    value = uuid.uuid4().hex
    while value in used_hashes:
        value = uuid.uuid4().hex
    used_hashes.add(value)
    return value


async def _generate_missing_hashes(
    data_list: list[Any],
    records: list[Any],
    find_record: Callable[[Any], Awaitable[Any]],
    used_hashes: set[str],
) -> dict[str, int]:
    result = {'database': 0, 'json': 0}
    pairs = [(data, await find_record(data)) for data in data_list]
    data_by_record: dict[int, list[Any]] = {}
    for data, record in pairs:
        if record is not None:
            data_by_record.setdefault(record.id, []).append(data)

    records_by_id = {record.id: record for record in records}
    for record_id, record_data in data_by_record.items():
        record = records_by_id[record_id]
        if len(record_data) > 1:
            raise ValueError(
                f'Multiple JSON entries identify the same database record {record_id}'
            )
        supplied_hashes = {data.hash for data in record_data if data.hash is not None}
        if record.hash is None:
            supplied_hash = next(iter(supplied_hashes), None)
            if supplied_hash is not None and any(
                other.id != record.id and other.hash == supplied_hash
                for other in records
            ):
                raise ValueError(
                    f'Hash "{supplied_hash}" already belongs to another database record'
                )
            record.hash = supplied_hash or _new_hash(used_hashes)
            used_hashes.add(record.hash)
            result['database'] += 1

    for record in records:
        if record.hash is None:
            record.hash = _new_hash(used_hashes)
            result['database'] += 1

    for data, record in pairs:
        if data.hash is None:
            data.hash = record.hash if record is not None else _new_hash(used_hashes)
            used_hashes.add(data.hash)
            result['json'] += 1

    return result


async def _find_by_hash_and_name(
    dao,
    *,
    hash_value: str | None,
    name: str,
):
    by_name = await dao.find_one_or_none({'name': name})
    by_hash = (
        await dao.find_one_or_none({'hash': hash_value})
        if hash_value is not None
        else None
    )
    if by_name is not None and by_hash is not None and by_name.id != by_hash.id:
        raise ValueError(f'Name "{name}" and hash "{hash_value}" identify different records')
    return by_hash or by_name


async def _find_great_ancient(dao: DAO, data: GreatAncientData) -> GreatAncientDB | None:
    return await _find_by_hash_and_name(
        dao.greatancient,
        hash_value=data.hash,
        name=data.name,
    )


async def _find_path(dao: DAO, data: PathData | SequenceData) -> PathDB | None:
    if isinstance(data, PathData):
        name, hash_value = data.name, data.hash
    else:
        name, hash_value = data.path_name, data.path_hash

    by_name = None
    if name:
        query = (
            select(PathDB)
            .join(
                SequenceDB,
                and_(SequenceDB.path_id == PathDB.id, SequenceDB.number == 0),
            )
            .where(SequenceDB.name == name)
        )
        result = await dao.session.execute(query)
        by_name_records = result.scalars().all()
        if len(by_name_records) > 1:
            raise ValueError(f'Multiple paths have the sequence-zero name "{name}"')
        by_name = by_name_records[0] if by_name_records else None
    by_hash = (
        await dao.path.find_one_or_none({'hash': hash_value})
        if hash_value is not None
        else None
    )
    if by_name is not None and by_hash is not None and by_name.id != by_hash.id:
        raise ValueError(f'Path name "{name}" and hash "{hash_value}" identify different records')
    return by_hash or by_name


async def _find_sequence(
    dao: DAO,
    data: SequenceData,
    path: PathDB | None,
) -> SequenceDB | None:
    if path is not None:
        return await dao.sequence.query_by_path_id(path.id, data.number)

    query = select(SequenceDB).where(SequenceDB.number == data.number)
    result = await dao.session.execute(query)
    candidates = result.scalars().all()
    hash_matches = [item for item in candidates if item.hash == data.hash] if data.hash else []
    name_matches = [item for item in candidates if item.name == data.name]
    if hash_matches and name_matches:
        matches = [item for item in hash_matches if item in name_matches]
        if not matches:
            raise ValueError(
                f'Sequence name "{data.name}" and hash "{data.hash}" '
                'identify different records'
            )
    else:
        matches = hash_matches or name_matches
    if len(matches) > 1:
        raise ValueError(
            f'Sequence "{data.name}" ({data.number}) is ambiguous without a path reference'
        )
    return matches[0] if matches else None


async def _resolve_great_ancient(
    dao: DAO,
    data: PathData,
) -> GreatAncientDB | None:
    if data.ga_hash is None and data.ga_name is None:
        return None
    return await _find_by_hash_and_name(
        dao.greatancient,
        hash_value=data.ga_hash,
        name=data.ga_name or '',
    )


async def _resolve_path(
    dao: DAO,
    data: SequenceData,
    paths_by_hash: dict[str, PathDB] | None = None,
    paths_by_name: dict[str, PathDB] | None = None,
) -> PathDB | None:
    if data.path_hash is None and data.path_name is None:
        return None
    by_hash = paths_by_hash.get(data.path_hash) if paths_by_hash and data.path_hash else None
    by_name = paths_by_name.get(data.path_name) if paths_by_name and data.path_name else None
    if by_hash is not None and by_name is not None and by_hash.id != by_name.id:
        raise ValueError(
            f'Path name "{data.path_name}" and hash "{data.path_hash}" '
            'identify different records'
        )
    if by_hash is not None or by_name is not None:
        return by_hash or by_name
    return await _find_path(dao, data)


async def _upsert_wiki_data(
    dao: DAO,
    great_ancients: list[GreatAncientData],
    paths: list[PathData],
    sequences: list[SequenceData],
) -> dict[str, int]:
    counts = {
        'great_ancients_added': 0,
        'great_ancients_updated': 0,
        'paths_added': 0,
        'paths_updated': 0,
        'sequences_added': 0,
        'sequences_updated': 0,
    }
    paths_by_hash: dict[str, PathDB] = {}
    paths_by_name: dict[str, PathDB] = {}

    for data in great_ancients:
        record = await _find_great_ancient(dao, data)
        values = _model_values(data)
        if record is None:
            await dao.greatancient.add(values)
            counts['great_ancients_added'] += 1
        else:
            await dao.greatancient.update_one(record, values)
            counts['great_ancients_updated'] += 1

    for data in paths:
        record = await _find_path(dao, data)
        great_ancient = await _resolve_great_ancient(dao, data)
        if (
            (data.ga_hash is not None or data.ga_name is not None)
            and great_ancient is None
        ):
            raise ValueError(f'Great ancient reference for path "{data.name}" was not found')
        if record is None and great_ancient is None:
            raise ValueError(
                f'Path "{data.name}" is new but has no resolvable ga_hash/ga_name reference'
            )

        values = _model_values(data, exclude={'name', 'ga_hash', 'ga_name'})
        if great_ancient is not None:
            values['ga_id'] = great_ancient.id

        if record is None:
            record = await dao.path.add(values)
            counts['paths_added'] += 1
        else:
            await dao.path.update_one(record, values)
            counts['paths_updated'] += 1
        if data.hash is not None:
            previous = paths_by_hash.get(data.hash)
            if previous is not None and previous.id != record.id:
                raise ValueError(f'Duplicate path hash "{data.hash}" in JSON data')
            paths_by_hash[data.hash] = record
        previous = paths_by_name.get(data.name)
        if previous is not None and previous.id != record.id:
            raise ValueError(f'Duplicate path name "{data.name}" in JSON data')
        paths_by_name[data.name] = record

    for data in sequences:
        path = await _resolve_path(dao, data, paths_by_hash, paths_by_name)
        if (
            (data.path_hash is not None or data.path_name is not None)
            and path is None
        ):
            raise ValueError(
                f'Path reference for sequence "{data.name}" ({data.number}) was not found'
            )
        record = await _find_sequence(dao, data, path)
        if record is None and path is None:
            raise ValueError(
                f'Sequence "{data.name}" ({data.number}) is new '
                'but has no resolvable path_hash/path_name reference'
            )

        values = _model_values(data, exclude={'path_hash', 'path_name'})
        if path is not None:
            values['path_id'] = path.id

        if record is None:
            await dao.sequence.add(values)
            counts['sequences_added'] += 1
        else:
            await dao.sequence.update_one(record, values)
            counts['sequences_updated'] += 1

    await dao.flush()
    return counts


def _great_ancient_data(record: GreatAncientDB) -> GreatAncientData:
    return GreatAncientData.model_validate({
        'name': record.name,
        'group': record.group,
        'hash': record.hash,
        'emodzi': record.emodzi,
        'custom_emodzi_id': record.custom_emodzi_id,
    })


def _path_data(record: PathDB) -> PathData:
    return PathData.model_validate({
        'name': record.name,
        'hash': record.hash,
        'emodzi': record.emodzi,
        'custom_emodzi_id': record.custom_emodzi_id,
        '_rsp_factor': record._rsp_factor,
        'ga_hash': record.ga.hash,
        'ga_name': record.ga.name,
    })


def _sequence_data(record: SequenceDB) -> SequenceData:
    return SequenceData.model_validate({
        'number': record.number,
        'name': record.name,
        'hash': record.hash,
        '_rsp_factor': record._rsp_factor,
        'path_hash': record.path.hash,
        'path_name': record.path.name,
    })


@connection()
async def export_wiki_data(
    *,
    session: AsyncSession,
) -> dict[str, int]:
    dao = DAO(session)
    great_ancients = await dao.greatancient.find_all()
    paths = await dao.path.find_all()
    sequences = await dao.sequence.find_all()

    _write_json(GAS_JSON, [_great_ancient_data(item) for item in great_ancients])
    _write_json(PATHS_JSON, [_path_data(item) for item in paths])
    _write_json(SEQUENCES_JSON, [_sequence_data(item) for item in sequences])
    return {
        'great_ancients': len(great_ancients),
        'paths': len(paths),
        'sequences': len(sequences),
    }


@connection()
async def generate_missing_hashes(
    *,
    session: AsyncSession,
) -> dict[str, dict[str, int]]:
    dao = DAO(session)
    great_ancient_data = _read_json(GAS_JSON, GreatAncientDataList)
    path_data = _read_json(PATHS_JSON, PathDataList)
    sequence_data = _read_json(SEQUENCES_JSON, SequenceDataList)
    great_ancients = await dao.greatancient.find_all()
    paths = await dao.path.find_all()
    sequences = await dao.sequence.find_all()

    used_hashes = {
        record.hash
        for records in (great_ancients, paths, sequences)
        for record in records
        if record.hash is not None
    }
    used_hashes.update(
        data.hash
        for data_list in (great_ancient_data, path_data, sequence_data)
        for data in data_list
        if data.hash is not None
    )

    async def find_great_ancient_record(data: Any) -> GreatAncientDB | None:
        if not isinstance(data, GreatAncientData):
            raise TypeError('Expected GreatAncientData')
        return await _find_great_ancient(dao, data)

    async def find_path_record(data: Any) -> PathDB | None:
        if not isinstance(data, PathData):
            raise TypeError('Expected PathData')
        return await _find_path(dao, data)

    async def find_sequence_record(data: Any) -> SequenceDB | None:
        if not isinstance(data, SequenceData):
            raise TypeError('Expected SequenceData')
        path = await _resolve_path(dao, data)
        return await _find_sequence(dao, data, path)

    counts = {
        'great_ancients': await _generate_missing_hashes(
            great_ancient_data,
            great_ancients,
            find_great_ancient_record,
            used_hashes,
        ),
        'paths': await _generate_missing_hashes(
            path_data,
            paths,
            find_path_record,
            used_hashes,
        ),
        'sequences': await _generate_missing_hashes(
            sequence_data,
            sequences,
            find_sequence_record,
            used_hashes,
        ),
    }

    await dao.flush()
    _write_json(GAS_JSON, great_ancient_data)
    _write_json(PATHS_JSON, path_data)
    _write_json(SEQUENCES_JSON, sequence_data)
    return counts


@connection()
async def update_wiki_data_from_json(
    *,
    session: AsyncSession,
) -> dict[str, int]:
    dao = DAO(session)
    return await _upsert_wiki_data(
        dao,
        _read_json(GAS_JSON, GreatAncientDataList),
        _read_json(PATHS_JSON, PathDataList),
        _read_json(SEQUENCES_JSON, SequenceDataList),
    )


@connection(commit=False)
async def check_wiki_data_json(
    *,
    session: AsyncSession,
) -> dict[str, dict[str, list[str]]]:
    dao = DAO(session)
    result: dict[str, dict[str, list[str]]] = {}
    tables = (
        ('great_ancients', _read_json(GAS_JSON, GreatAncientDataList), _find_great_ancient),
        ('paths', _read_json(PATHS_JSON, PathDataList), _find_path),
    )

    for table_name, data_list, finder in tables:
        differences = {'missing': [], 'different': []}
        for data in data_list:
            record = await finder(dao, data)
            label = getattr(data, 'name')
            if record is None:
                differences['missing'].append(label)
                continue
            changed_fields = [
                field for field, value in _model_values(data).items()
                if field not in {'ga_hash', 'ga_name', 'path_hash', 'path_name'}
                and getattr(record, field) != value
            ]
            if changed_fields:
                differences['different'].append(f'{label}: {", ".join(changed_fields)}')
        result[table_name] = differences

    differences = {'missing': [], 'different': []}
    for data in _read_json(SEQUENCES_JSON, SequenceDataList):
        path = await _resolve_path(dao, data)
        record = await _find_sequence(dao, data, path)
        label = f'{data.name} ({data.number})'
        if record is None:
            differences['missing'].append(label)
            continue
        changed_fields = [
            field for field, value in _model_values(
                data,
                exclude={'path_hash', 'path_name'},
            ).items()
            if getattr(record, field) != value
        ]
        if path is not None and record.path_id != path.id:
            changed_fields.append('path_id')
        elif (
            path is None
            and (data.path_hash is not None or data.path_name is not None)
        ):
            changed_fields.append('path reference not found')
        if changed_fields:
            differences['different'].append(f'{label}: {", ".join(changed_fields)}')
    result['sequences'] = differences

    for data in _read_json(PATHS_JSON, PathDataList):
        path = await _find_path(dao, data)
        if path is None or (data.ga_hash is None and data.ga_name is None):
            continue
        great_ancient = await _resolve_great_ancient(dao, data)
        if great_ancient is None:
            result['paths']['different'].append(f'{data.name}: great ancient reference not found')
        elif path.ga_id != great_ancient.id:
            result['paths']['different'].append(f'{data.name}: ga_id')

    return result


@connection()
async def transfer_wiki_data_from_database(
    source_database_url: str,
    *,
    session: AsyncSession,
) -> dict[str, int]:
    source_engine = create_async_engine(source_database_url)
    source_session_factory = async_sessionmaker(source_engine, expire_on_commit=False)

    try:
        async with source_session_factory() as source_session:
            source_dao = DAO(source_session)
            target_dao = DAO(session)
            great_ancients = [
                _great_ancient_data(item)
                for item in await source_dao.greatancient.find_all()
            ]
            paths = [
                _path_data(item)
                for item in await source_dao.path.find_all()
            ]
            sequences = [
                _sequence_data(item)
                for item in await source_dao.sequence.find_all()
            ]
            return await _upsert_wiki_data(
                target_dao,
                great_ancients,
                paths,
                sequences,
            )
    finally:
        await source_engine.dispose()


if __name__ == '__main__':
    print(asyncio.run(generate_missing_hashes()))
