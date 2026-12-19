import unittest

from app.validate.api.question import QueryQuestionCreate


class QuestionValidationTests(unittest.TestCase):
    def test_create_accepts_null_tags(self):
        request = QueryQuestionCreate.model_validate({
            'purpose_user_id': 1,
            'question': {
                'body': 'Что Скованный может медленно делать с врагами?',
                'description': 'Вопрос по Пути Скованного',
                'tags': None,
                'correct_answers': ['Взваливать на них собственное бедственное положение'],
                'incorrect_answers': ['Вытягивать желания', 'Заменять жизнь', 'Превращать в мутантов'],
            },
        })
        self.assertEqual(request.question.tags, [])
