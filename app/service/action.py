from app.logic.action import ActionLogic
from app.service.base import BaseService
from app.validate.api.action import QueryAction


class ActionService(BaseService):
    async def list_actions(self):
        return await ActionLogic(self.session, self.user_id).list_actions()

    async def execute(self, query: QueryAction, request_id: str | None = None):
        purpose = query.item.purpose_user_id if query.item else None
        logic = ActionLogic(self.session, self.user_id, purpose_user_id=purpose)
        return await logic.execute(query, request_id)
