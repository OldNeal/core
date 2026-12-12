from app.db.dao.base import BaseDAO
from app.db.models.question import EruditeDB


class EruditeDAO(BaseDAO[EruditeDB]):
    model = EruditeDB
