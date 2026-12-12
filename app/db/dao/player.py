from app.db.dao.base import BaseDAO
from app.db.models.player import PlayerDB


class PlayerDAO(BaseDAO[PlayerDB]):
    model = PlayerDB
