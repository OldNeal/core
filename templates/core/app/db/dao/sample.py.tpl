from app.db.dao.base import BaseDAO
from app.db.models.sample import SampleDB


class SampleDAO(BaseDAO[SampleDB]):
    model = SampleDB
