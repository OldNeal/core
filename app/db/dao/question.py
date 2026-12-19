from app.db.dao.base import BaseDAO
from app.db.models.player import PlayerDB
from app.db.models.question import EruditeDB, QuestionDB, AnswerQuestionDB, ResultsQuestionDB
from sqlalchemy import select, func, or_, case, cast, String
from sqlalchemy.orm import selectinload
from datetime import datetime


class QuestionDAO(BaseDAO[QuestionDB]):
    model = QuestionDB
    load = [selectinload(model.answers)]

    def _questions_query(self):
        query = select(self.model).order_by(self.model.id)
        if self.load:
            query = query.options(*self.load)
        return query

    def _matches_text(self, term: str):
        return or_(
            func.lower(self.model.body).contains(term, autoescape=True),
            func.lower(func.coalesce(self.model.description, '')).contains(term, autoescape=True),
        )

    def _matches_tag(self, term: str):
        tags = case((func.json_typeof(self.model.tags) == 'array', self.model.tags))
        tag = func.json_array_elements_text(tags).column_valued('question_tag')
        matching_tag = select(1).where(func.lower(tag).contains(term, autoescape=True)).exists()
        return matching_tag

    async def search_paginated(self, value: str, page: int | None = None, per_page: int = 5):
        query = self._questions_query().where(
            self.model.is_hidden.is_(False),
            self.model.is_deleted.is_(False),
            self._matches_text(value.strip().lower()),
        )
        return await self.paginate(query, page, per_page)

    async def visible_question_texts(self):
        query = select(self.model.id, self.model.body).where(
            self.model.is_hidden.is_(False),
            self.model.is_deleted.is_(False),
        )
        return (await self.session.execute(query)).all()

    async def find_all_paginated(self, filters: dict | None = None, page: int | None = None, per_page: int = 5):
        query = self._questions_query().where(
            self.model.is_hidden.is_(False),
            self.model.is_deleted.is_(False),
        ).filter_by(**(filters or {}))
        return await self.paginate(query, page, per_page)

    async def find_for_user_paginated(self, user_id: int, page: int | None = None, per_page: int = 5):
        query = (
            self._questions_query()
            .join(EruditeDB, self.model.author_id == EruditeDB.id)
            .join(PlayerDB, EruditeDB.player_id == PlayerDB.id)
            .where(
                PlayerDB.user_id == user_id,
                self.model.is_deleted.is_(False),
            )
        )
        return await self.paginate(query, page, per_page)

    async def count_created_by_user(self, user_id: int):
        query = (
            select(func.count(self.model.id))
            .join(EruditeDB, self.model.author_id == EruditeDB.id)
            .join(PlayerDB, EruditeDB.player_id == PlayerDB.id)
            .where(PlayerDB.user_id == user_id)
        )
        return await self.session.scalar(query) or 0

    async def find_random(self):
        query = self._questions_query().order_by(None).order_by(func.random()).limit(1)
        result = await self.session.execute(query)
        return result.unique().scalars().first()

    async def find_random_with_answer_counts(
        self,
        correct_count: int,
        incorrect_count: int,
        erudite_id: int,
        answered_after: datetime,
        incorrect_answered_after: datetime,
        tag: str | None = None,
        *,
        include: list[str] | None = None,
        exclude: list[str] | None = None,
    ):
        correct_answers_query = (
            select(func.count(AnswerQuestionDB.id))
            .where(
                AnswerQuestionDB.question_id == self.model.id,
                AnswerQuestionDB.is_correct.is_(True),
            )
        )
        recent_answer = (
            select(ResultsQuestionDB.id)
            .where(
                ResultsQuestionDB.answer_id == AnswerQuestionDB.id,
                ResultsQuestionDB.erudite_id == erudite_id,
                ResultsQuestionDB.created_at >= answered_after,
            )
            .exists()
        )
        recent_incorrect_answer = (
            select(ResultsQuestionDB.id)
            .join(AnswerQuestionDB, ResultsQuestionDB.answer_id == AnswerQuestionDB.id)
            .where(
                AnswerQuestionDB.question_id == self.model.id,
                AnswerQuestionDB.is_correct.is_(False),
                ResultsQuestionDB.erudite_id == erudite_id,
                ResultsQuestionDB.created_at >= incorrect_answered_after,
            )
            .correlate(self.model)
            .exists()
        )
        correct_answers_count = (
            correct_answers_query
            .where(~recent_answer)
            .correlate(self.model)
            .scalar_subquery()
        )
        incorrect_answers_count = (
            select(func.count(AnswerQuestionDB.id))
            .where(
                AnswerQuestionDB.question_id == self.model.id,
                AnswerQuestionDB.is_correct.is_(False),
            )
            .correlate(self.model)
            .scalar_subquery()
        )
        tags = case((func.json_typeof(self.model.tags) == 'array', self.model.tags))
        tag_value = func.json_array_elements_text(tags).column_valued('available_tag')
        tag_count = select(func.count(tag_value)).where(
            func.trim(tag_value) != '',
        ).scalar_subquery()
        query = (
            self._questions_query()
            .where(
                self.model.is_hidden.is_(False),
                self.model.is_deleted.is_(False),
                tag_count >= 0,
                correct_answers_count >= correct_count,
                incorrect_answers_count >= incorrect_count,
                ~recent_incorrect_answer,
            )
            .order_by(None)
            .order_by(func.random())
            .limit(1)
        )
        if tag is not None:
            query = query.where(
                func.lower(cast(self.model.tags, String)).contains(tag.strip().lower(), autoescape=True)
            )
        included_terms = (term.strip().lower() for term in include or ())
        excluded_terms = (term.strip().lower() for term in exclude or ())
        query = query.where(
            *(self._matches_tag(term) for term in included_terms if term),
            *(~self._matches_tag(term) for term in excluded_terms if term),
        )
        result = await self.session.execute(query)
        return result.unique().scalars().first()

    async def recently_answered_correct_ids(
        self,
        erudite_id: int,
        question_id: int,
        answered_after: datetime,
    ):
        query = (
            select(AnswerQuestionDB.id)
            .join(ResultsQuestionDB, ResultsQuestionDB.answer_id == AnswerQuestionDB.id)
            .where(
                AnswerQuestionDB.question_id == question_id,
                AnswerQuestionDB.is_correct.is_(True),
                ResultsQuestionDB.erudite_id == erudite_id,
                ResultsQuestionDB.created_at >= answered_after,
            )
        )
        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def answer_statistics(self, question_id: int):
        query = (
            select(
                AnswerQuestionDB.id,
                AnswerQuestionDB.body,
                AnswerQuestionDB.is_correct,
                func.count(ResultsQuestionDB.id).label('count'),
            )
            .outerjoin(ResultsQuestionDB, ResultsQuestionDB.answer_id == AnswerQuestionDB.id)
            .where(AnswerQuestionDB.question_id == question_id)
            .group_by(AnswerQuestionDB.id, AnswerQuestionDB.body, AnswerQuestionDB.is_correct)
            .order_by(AnswerQuestionDB.id)
        )
        result = await self.session.execute(query)
        return list(result.all())
