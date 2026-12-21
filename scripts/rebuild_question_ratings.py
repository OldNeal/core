"""Rebuild quiz ratings from saved answers: python -m scripts.rebuild_question_ratings [--apply]."""
import argparse
import asyncio

from sqlalchemy import bindparam, select, text, update
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.db.base import async_session_maker
from app.db.models.question import AnswerQuestionDB, EruditeDB, QuestionDB, ResultsQuestionDB
from app.db.models.main import UserDB  # noqa: F401 — imports the full model graph, including PlayerDB.
from app.logic.glicko2 import Rating, update_rating


def calculate_ratings(answers):
    """Replay (player id, question id, correctness) in chronological order."""
    players, questions = {}, {}
    count = 0
    for player_id, question_id, correct in answers:
        player = players.get(player_id, Rating())
        question = questions.get(question_id, Rating())
        players[player_id] = update_rating(player, [(question, float(correct))])
        questions[question_id] = update_rating(question, [(player, float(not correct))])
        count += 1
    return players, questions, count


async def rebuild(apply=False):
    async with async_session_maker() as session:
        async with session.begin():
            if apply:
                # Block answer submission and edits until the reset and replay commit together.
                await session.execute(text('LOCK TABLE "ResultsQuizDB", "AnswerQuizDB", "QuestionDB", "EruditeDB" IN ACCESS EXCLUSIVE MODE'))
            statement = (
                select(ResultsQuestionDB.erudite_id, AnswerQuestionDB.question_id, AnswerQuestionDB.is_correct)
                .join(AnswerQuestionDB, ResultsQuestionDB.answer_id == AnswerQuestionDB.id)
                .order_by(ResultsQuestionDB.created_at, ResultsQuestionDB.id)
            )
            rows = await session.stream(statement)
            answers = [tuple(row) async for row in rows]
            players, questions, count = calculate_ratings(answers)
            if apply:
                for model, ratings in ((EruditeDB, players), (QuestionDB, questions)):
                    await session.execute(update(model).values(rating=1000.0, rating_deviation=350.0, rating_volatility=0.06))
                    if ratings:
                        query = (update(model.__table__).where(model.id == bindparam('entity_id'))
                                 .values(rating=bindparam('new_rating'), rating_deviation=bindparam('new_deviation'), rating_volatility=bindparam('new_volatility')))
                        await session.execute(query, [
                            {'entity_id': entity_id, 'new_rating': rating.value,
                             'new_deviation': rating.deviation, 'new_volatility': rating.volatility}
                            for entity_id, rating in ratings.items()
                        ])
            return count, len(players), len(questions)


def main():
    parser = argparse.ArgumentParser(description='Пересчитать рейтинги игроков и вопросов по сохранённым ответам')
    parser.add_argument('--apply', action='store_true', help='Записать пересчитанные рейтинги в базу')
    args = parser.parse_args()
    count, players, questions = asyncio.run(rebuild(args.apply))
    print(f'Ответов: {count}; игроков: {players}; вопросов: {questions}. ' +
          ('Рейтинги сохранены.' if args.apply else 'Проверка без записи; для сохранения укажите --apply.'))


if __name__ == '__main__':
    main()
