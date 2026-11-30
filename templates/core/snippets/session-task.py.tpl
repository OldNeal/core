from app.db.dao.models import DAO
from app.db.decor import get_dao


@get_dao(commit=False)
async def count_samples(dao: DAO) -> int:
    return await dao.sample.count()
