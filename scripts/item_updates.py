import asyncio
import json
import sys
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, field_validator
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.db.dao.models import DAO
from app.db.decor import connection
from app.db.models.item import ItemSketchDB
from app.validate.api.item import ItemParameters

ITEM_SKETCHES_JSON = PROJECT_ROOT / 'bd_data' / 'item_sketches.json'
ITEM_SKETCH_FIELDS = (
    'name',
    'tag',
    'hash',
    'description',
    'emodzi',
    'custom_emodzi_id',
    'data',
    'actions',
    'parameters',
)


class ItemSketchData(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)

    name: str = Field(min_length=1)
    tag: str = Field(min_length=1)
    hash: str = Field(min_length=1)
    description: str | None = None
    emodzi: str | None = None
    custom_emodzi_id: str | None = None
    data: dict[str, Any] = Field(default_factory=dict)
    actions: dict[str, Any] = Field(default_factory=dict)
    parameters: dict[str, bool] = Field(default_factory=dict)

    @field_validator('parameters')
    @classmethod
    def validate_parameters(cls, value: dict[str, bool]) -> dict[str, bool]:
        ItemParameters.model_validate(value)
        return value


ItemSketchDataList = TypeAdapter(list[ItemSketchData])


def _read_item_sketches(filename: str | Path) -> list[ItemSketchData]:
    path = Path(filename)
    return ItemSketchDataList.validate_json(path.read_text(encoding='utf-8'))


async def _find_item_sketch(dao: DAO, data: ItemSketchData) -> ItemSketchDB | None:
    by_tag = await dao.item_sketch.find_one_or_none({'tag': data.tag})
    by_hash = await dao.item_sketch.find_one_or_none({'hash': data.hash})

    if by_tag is not None and by_hash is not None and by_tag.id != by_hash.id:
        raise ValueError(
            f'Item sketch tag "{data.tag}" and hash "{data.hash}" '
            'belong to different database records'
        )
    return by_tag or by_hash


async def _upsert_item_sketches(
    dao: DAO,
    sketches: list[ItemSketchData],
) -> dict[str, int]:
    result = {'added': 0, 'updated': 0}
    for sketch_data in sketches:
        values = sketch_data.model_dump(exclude_unset=True)
        sketch = await _find_item_sketch(dao, sketch_data)
        if sketch is None:
            await dao.item_sketch.add(values)
            result['added'] += 1
        else:
            await dao.item_sketch.update_one(sketch, values)
            result['updated'] += 1

    await dao.flush()
    return result


@connection()
async def export_item_sketches_json(
    filename: str | Path = ITEM_SKETCHES_JSON,
    *,
    session: AsyncSession,
) -> int:
    dao = DAO(session)
    sketches = await dao.item_sketch.find_all()
    data = [
        ItemSketchData.model_validate(
            {field: getattr(sketch, field) for field in ITEM_SKETCH_FIELDS}
        ).model_dump()
        for sketch in sketches
    ]

    path = Path(filename)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=4),
        encoding='utf-8',
    )
    return len(data)


@connection()
async def update_item_sketches_from_json(
    filename: str | Path = ITEM_SKETCHES_JSON,
    *,
    session: AsyncSession,
) -> dict[str, int]:
    dao = DAO(session)
    return await _upsert_item_sketches(dao, _read_item_sketches(filename))


@connection(commit=False)
async def check_item_sketches_json(
    filename: str | Path = ITEM_SKETCHES_JSON,
    *,
    session: AsyncSession,
) -> dict[str, list[str]]:
    dao = DAO(session)
    differences: dict[str, list[str]] = {'missing': [], 'different': []}

    for data in _read_item_sketches(filename):
        sketch = await _find_item_sketch(dao, data)
        if sketch is None:
            differences['missing'].append(data.tag)
            continue

        changed_fields = [
            field
            for field, value in data.model_dump(exclude_unset=True).items()
            if getattr(sketch, field) != value
        ]
        if changed_fields:
            differences['different'].append(
                f'{data.tag}: {", ".join(changed_fields)}'
            )

    return differences


@connection()
async def transfer_item_sketches_from_database(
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
            source_sketches = await source_dao.item_sketch.find_all()
            data = [
                ItemSketchData.model_validate(
                    {field: getattr(sketch, field) for field in ITEM_SKETCH_FIELDS}
                )
                for sketch in source_sketches
            ]
            return await _upsert_item_sketches(target_dao, data)
    finally:
        await source_engine.dispose()


if __name__ == '__main__':
    print(asyncio.run(update_item_sketches_from_json()))
