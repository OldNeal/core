from __future__ import annotations

from app.logic.question import QuestionLogic
from app.service.base import BaseService
from app.validate.api.question import QueryQuestionCreate, QueryQuestionUpdate


class QuestionService(BaseService):
    def __init__(self, session, user_id: int | None = None, purpose_user_id: int | None = None, is_admin: bool = False):
        super().__init__(session, user_id, purpose_user_id, is_admin)
        self.logic = QuestionLogic(session, user_id=user_id, purpose_user_id=purpose_user_id, is_admin=self.is_admin)

    async def create_question(self, data: QueryQuestionCreate):
        return await self.logic.create_question(data)

    async def update_question(self, data: QueryQuestionUpdate):
        return await self.logic.update_question(data)

    async def delete_question(self, question_id: int):
        return await self.logic.delete_question(question_id)

    async def hide_question(self, question_id: int):
        return await self.logic.hide_question(question_id)

    async def answer_the_question(self, question_id: int, answer_id: int, *, chat_id=None, server_id=None):
        return await self.logic.answer_the_question(question_id, answer_id, chat_id=chat_id, server_id=server_id)

    async def answer_the_question_incorrect(self, question_id: int):
        return await self.logic.answer_the_question_incorrect(question_id)

    async def answer_the_question_wrong(self, question_id: int):
        return await self.logic.answer_the_question_incorrect(question_id)

    async def search(self, value: str, page: int | None = None, per_page: int = 5):
        return await self.logic.search(value, page, per_page)

    async def similar(self, value: str, limit: int = 5, min_similarity: float = 0.7, backend: str = 'chat'):
        return await self.logic.similar(value, limit, min_similarity, backend)

    async def list(self, page: int | None = None, per_page: int = 5):
        return await self.logic.list(page, per_page)

    async def author(self, question_id: int):
        return await self.logic.author(question_id)

    async def author_count(self, author_user_id: int):
        return await self.logic.author_count(author_user_id)

    async def random_question(
        self,
        correct_count: int = 1,
        incorrect_count: int = 3,
        tag: str | None = None,
        *,
        include: list[str] | None = None,
        exclude: list[str] | None = None,
    ):
        return await self.logic.random_question(
            correct_count,
            incorrect_count,
            tag,
            include=include,
            exclude=exclude,
        )

    async def my_questions(self, page: int | None = None, per_page: int = 5):
        return await self.logic.my_questions(page, per_page)

    async def statistics(self, question_id: int):
        return await self.logic.statistics(question_id)

    async def user_answer_statistics(self):
        return await self.logic.user_answer_statistics()

    async def get_daily_question_limit(self, *, chat_id=None, server_id=None):
        return await self.logic.get_daily_question_limit(chat_id=chat_id, server_id=server_id)
