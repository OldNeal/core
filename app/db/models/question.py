from sqlalchemy import String, BigInteger, ForeignKey, Numeric, JSON, inspect, ARRAY, false
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.db.models.player import PlayerDB

class RatingMixin:
    rating: Mapped[float] = mapped_column(default=1000.0, server_default='1000')
    rating_deviation: Mapped[float] = mapped_column(default=350.0, server_default='350')
    rating_volatility: Mapped[float] = mapped_column(default=0.06, server_default='0.06')


class QuestionDB(RatingMixin, Base):
    body: Mapped[str]
    description: Mapped[str | None] = mapped_column(default=None)
    difficulty: Mapped[int] = mapped_column(default=5, server_default='5')
    tags: Mapped[list[str]] = mapped_column(JSON, default=list, server_default='[]')
    is_hidden: Mapped[bool] = mapped_column(default=False, server_default='false', nullable=False)
    is_deleted: Mapped[bool] = mapped_column(default=False, server_default='false', nullable=False)
    achievement_tracked: Mapped[bool] = mapped_column(server_default=false())
    author_id: Mapped[int] = mapped_column(ForeignKey('EruditeDB.id'), default=None)
    author: Mapped['EruditeDB'] = relationship('EruditeDB', uselist=False, lazy='joined', back_populates='questions')
    answers: Mapped[list['AnswerQuestionDB']] = relationship('AnswerQuestionDB', uselist=True, lazy='joined', back_populates='question', cascade='all, delete-orphan')

    @property
    def answer_ids(self):
        return {answer.id:answer for answer in self.answers}
    
class AnswerQuestionDB(Base):
    __tablename__ = 'AnswerQuizDB'

    body: Mapped[str]
    question_id: Mapped[int] = mapped_column(ForeignKey('QuestionDB.id'))
    question: Mapped[QuestionDB] = relationship('QuestionDB', uselist=False, lazy='joined', back_populates='answers')
    is_correct: Mapped[bool]
    results: Mapped[list['ResultsQuestionDB']] = relationship('ResultsQuestionDB', uselist=True, lazy='select', back_populates='answer', cascade='all, delete-orphan')

class ResultsQuestionDB(Base):
    __tablename__ = 'ResultsQuizDB'
    achievement_difficulty: Mapped[int | None]

    erudite_id: Mapped[int] = mapped_column(ForeignKey('EruditeDB.id'))    
    erudite: Mapped['EruditeDB | None'] = relationship('EruditeDB', uselist=False, lazy='joined', back_populates='results')
    answer_id: Mapped[int] = mapped_column(ForeignKey('AnswerQuizDB.id'))
    answer: Mapped[AnswerQuestionDB] = relationship('AnswerQuestionDB', uselist=False, lazy='joined', back_populates='results')

class EruditeDB(RatingMixin, Base):
    player_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('PlayerDB.id'))
    player: Mapped['PlayerDB'] = relationship('PlayerDB', uselist=False, lazy='select', back_populates='erudite')
    results: Mapped[list[ResultsQuestionDB]] = relationship('ResultsQuestionDB', uselist=True, lazy='select', cascade='all, delete-orphan')
    questions: Mapped[list['QuestionDB']] = relationship('QuestionDB', uselist=True, lazy='select', back_populates='author', cascade='all')
