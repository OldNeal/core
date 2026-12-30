from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import Base
from app.db.dao.base import BaseDAO
from app.db.models.main import TgUserDB, UserDB
from app.db.models.organ import MemberDB, OrganDB
from app.db.dao.achievement import AchievementDAO
from app.db.dao.buff import BuffDAO
from app.db.dao.user_metrics import UserMetricsDAO
from app.db.dao.promocode import PromoCodeDAO
from app.db.dao.user import UserDAO
from app.db.dao.chat import ChatDAO
from app.db.dao.tg_chat import TgChatDAO
from app.db.dao.tg_user import TgUserDAO
from app.db.dao.ds_user import DsUserDAO
from app.db.dao.ds_server import DsServerDAO
from app.db.dao.advancement import AdvancementDAO
from app.db.dao.beyonder import BeyonderDAO
from app.db.dao.path import PathDAO
from app.db.dao.sequence import SequenceDAO
from app.db.dao.great_ancient import GreatAncientDAO
from app.db.dao.organ import OrganDAO
from app.db.dao.organ_event import OrganEventDAO
from app.db.dao.organ_quest import OrganQuestDAO
from app.db.dao.member import MemberDAO
from app.db.dao.news_paper import NewsPaperDAO
from app.db.dao.reader import ReaderDAO
from app.db.dao.player import PlayerDAO
from app.db.dao.game import GameDAO
from app.db.dao.leaderboard import LeaderboardDAO
from app.db.dao.erudite import EruditeDAO
from app.db.dao.question import QuestionDAO
from app.db.dao.answer_question import AnswerQuestionDAO
from app.db.dao.results_question import ResultsQuestionDAO
from app.db.dao.item_sketch import ItemSketchDAO
from app.db.dao.inventory import InventoryDAO
from app.db.dao.warehouse import WarehouseDAO
from app.db.dao.warehouse_access import WarehouseAccessDAO
from app.db.dao.item import ItemDAO


class DAO:
    def __init__(self, session: AsyncSession):
        if type(session) != AsyncSession:
            raise TypeError('This session is not AsyncSession')
        self.session = session
        self.user = UserDAO(self.session)
        self.chat = ChatDAO(self.session)
        self.tgchat = TgChatDAO(self.session)
        self.tguser = TgUserDAO(self.session)
        self.ds_user = DsUserDAO(self.session)
        self.ds_server = DsServerDAO(self.session)
        self.beyonder = BeyonderDAO(self.session)
        self.advancement = AdvancementDAO(self.session)
        self.user_metrics = UserMetricsDAO(self.session)
        self.achievement = AchievementDAO(self.session)
        self.buff = BuffDAO(self.session)
        self.path = PathDAO(self.session)
        self.sequence = SequenceDAO(self.session)
        self.greatancient = GreatAncientDAO(self.session)
        self.organ = OrganDAO(self.session)
        self.organ_event = OrganEventDAO(self.session)
        self.organ_quest = OrganQuestDAO(self.session)
        self.member = MemberDAO(self.session)
        self.news_paper = NewsPaperDAO(self.session)
        self.reader = ReaderDAO(self.session)
        self.player = PlayerDAO(self.session)
        self.game = GameDAO(self.session)
        self.leaderboard = LeaderboardDAO(self.session)
        self.erudite = EruditeDAO(self.session)
        self.question = QuestionDAO(self.session)
        self.answer_question = AnswerQuestionDAO(self.session)
        self.results_question = ResultsQuestionDAO(self.session)
        self.item_sketch = ItemSketchDAO(self.session)
        self.inventory = InventoryDAO(self.session)
        self.warehouse = WarehouseDAO(self.session)
        self.warehouse_access = WarehouseAccessDAO(self.session)
        self.item = ItemDAO(self.session)
        self.promo_code = PromoCodeDAO(self.session)

    async def record_organ_account_removal(self, user_id: int, *, actor_user_id: int, reason: str) -> None:
        organ_id = await self.member.get_organ_id(user_id)
        if organ_id is None or not await self.organ.lock_by_id(organ_id):
            return
        query = (
            select(OrganDB.name, MemberDB.rank, MemberDB.titul)
            .join(MemberDB, MemberDB.organ_id == OrganDB.id)
            .where(OrganDB.id == organ_id, MemberDB.user_id == user_id)
        )
        row = (await self.session.execute(query)).one_or_none()
        if row is not None:
            self.organ_event.record(
                organ_id, row.name, 'member_account_removed',
                actor_user_id=actor_user_id, target_user_id=user_id,
                details={'reason': reason, 'old_rank': row.rank, 'old_title': row.titul},
            )

    async def flush(self):
        await self.session.flush()  

    async def commit(self):
        await self.session.commit()    

    async def close(self):
        await self.session.close()        
        
    async def rollback(self):
        await self.session.rollback()  

    @classmethod
    def update_object(self, record, values: dict):
        return BaseDAO.update_obj(record, values)
