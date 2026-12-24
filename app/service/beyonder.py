from app.logic.beyonder import BeyonderLogic
from app.service.base import BaseService
from app.validate.api.beyonder import CreateAdvancement

class BeyonderService(BaseService):
    def __init__(self, session, user_id: int | None = None, purpose_user_id: int | None = None, is_admin: bool = False):
        super().__init__(session, user_id, purpose_user_id, is_admin)
        self.logic = BeyonderLogic(session, user_id=user_id, purpose_user_id=purpose_user_id, is_admin=self.is_admin)
        
    async def drink(self, path_name: str | None = None, path_id: int | None = None, seq: int = 9):
        return await self.logic.drink(path_name, path_id, seq)
    
    async def info(self):
        return await self.logic.info()

    async def meditate(self, points: int):
        return await self.logic.meditate(points)

    async def sistem_info(self):
        return await self.logic.sistem_info()
    
    async def upseq(self, new_seq: int | None = None, path_name: str | None = None):
        return await self.logic.upseq(new_seq, path_name)
    
    async def downseq(self, new_seq: int | None = None, path_name: str | None = None):
        return await self.logic.downseq(new_seq, path_name)
    
    async def time_info(self, to_raise: bool = False):
        return await self.logic.time_info(to_raise)
    
    async def replace_time(self, new_time):
        return await self.logic.replace_time(new_time)
 
    async def edit_time(self, delta, operator: str):
        return await self.logic.edit_time(delta, operator)

    async def kill(self):
        return await self.logic.kill()

    async def study_method_action(self, study_points: int):
        return await self.logic.study_method_action(study_points)

    async def list(self, path_id: int, page: int | None = None, per_page: int = 5):
        return await self.logic.list(path_id, page, per_page)

    async def advancement_history(self, page: int, per_page: int):
        return await self.logic.advancement_history(page, per_page)

    async def restore_advancement(self):
        return await self.logic.restore_advancement()

    async def restore_all_advancements(self):
        return await self.logic.restore_all_advancements()

    async def create_advancement(self, query: CreateAdvancement):
        return await self.logic.create_advancement(query)
