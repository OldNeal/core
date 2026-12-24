from app.db.dao.base import BaseDAO
from app.db.models.item import ItemSketchDB
from sqlalchemy import select, or_


class ItemSketchDAO(BaseDAO[ItemSketchDB]):
    model = ItemSketchDB

    @staticmethod
    def search_filter(query: str):
        value = query.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
        filters = [ItemSketchDB.name.ilike(f'%{value}%', escape='\\'),
                   ItemSketchDB.tag.ilike(f'%{value}%', escape='\\')]
        if query.isascii() and query.isdecimal() and len(query) <= 19:
            item_id = int(query)
            if str(item_id) == query and item_id <= 9223372036854775807:
                filters.append(ItemSketchDB.id == item_id)
        return or_(*filters)

    async def search_paginated(self, value: str, page: int | None, per_page: int):
        query = select(self.model).where(self.search_filter(value)).order_by(self.model.id)
        return await self.paginate(query, page, per_page)

    async def by_tags(self, tags: set[str]):
        return list(await self.session.scalars(select(self.model).where(self.model.tag.in_(tags))))

    async def query_by_tag(self, tag: str):
        return await self.find_one_or_none({'tag': tag})

    async def lock_by_tag(self, tag: str):
        statement = (select(self.model).where(self.model.tag == tag)
                     .with_for_update().execution_options(populate_existing=True))
        return await self.session.scalar(statement)
