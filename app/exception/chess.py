from app.exception.base import BaseException


class ChessError(BaseException):
    status_code = 400


class ChessSquareError(ChessError):
    default_message = 'Некорректная клетка'


class ChessFinishedError(ChessError):
    default_message = 'Партия завершена. Начните новую: /chess'


class ChessCheckmateError(ChessFinishedError):
    default_message = 'Мат. Партия завершена. Начните новую: /chess'


class ChessMoveError(ChessError):
    default_message = 'Недопустимый ход'


class ChessKingInCheckError(ChessMoveError):
    default_message = 'Король окажется под шахом'


class ChessInCheckError(ChessMoveError):
    default_message = 'Шах! Защитите короля'


class ChessChoosePieceError(ChessError):
    default_message = 'Выберите фигуру стороны, которая ходит'


class ChessDataError(ChessError):
    default_message = 'Некорректные данные шахматной партии'


class ChessGameNotFoundError(ChessError):
    status_code = 404
    default_message = 'Шахматная партия не найдена'


class ChessChallengeError(ChessError):
    default_message = 'Нельзя выполнить это действие с вызовом'


class ChessTurnError(ChessError):
    default_message = 'Сейчас ход другого игрока'
