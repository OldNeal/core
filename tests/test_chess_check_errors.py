import unittest

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from app.api.endpoints.chess import chess_router
from app.api.endpoints.player import player_router
from app.exception.base import BaseException as CoreError
from app.exception.chess import ChessInCheckError, ChessKingInCheckError, ChessMoveError
from app.logic.chess import ChessLogic


class ChessCheckErrorsTest(unittest.TestCase):
    def setUp(self):
        self.logic = ChessLogic()

    def test_move_exposes_king(self):
        game = {'fen': 'k3r3/8/8/8/8/8/4R3/4K3 w - - 0 1', 'moves': []}
        board = self.logic.chess_select(game, None, 'e2')
        self.assertIn('d2', board.attacked_squares)
        with self.assertRaises(ChessKingInCheckError) as error:
            self.logic.chess_select(game, 'e2', 'd2')
        self.assertEqual(error.exception.details, 'Король окажется под шахом')
        self.assertEqual(self.logic.chess_select(game, 'e2', 'e3').game.moves, ['e2e3'])

    def test_move_does_not_resolve_check(self):
        game = {'fen': 'k3r3/8/8/8/8/8/P7/4K3 w - - 0 1', 'moves': []}
        board = self.logic.chess_select(game, None, 'a2')
        self.assertTrue(board.is_check)
        self.assertIn('a3', board.attacked_squares)
        with self.assertRaises(ChessInCheckError) as error:
            self.logic.chess_select(game, 'a2', 'a3')
        self.assertEqual(error.exception.details, 'Шах! Защитите короля')
        self.assertNotIsInstance(error.exception, ChessKingInCheckError)
        with self.assertRaises(ChessMoveError) as error:
            self.logic.chess_select(game, 'a2', 'a5')
        self.assertNotIsInstance(error.exception, ChessKingInCheckError)

    def test_error_returned_through_api(self):
        app = FastAPI()
        app.include_router(chess_router)

        @app.exception_handler(CoreError)
        async def handler(request, exc):
            return JSONResponse(status_code=exc.status_code, content=exc.content)

        game = {'fen': 'k3r3/8/8/8/8/8/P7/4K3 w - - 0 1', 'moves': []}
        response = TestClient(app).post('/chess/select', json={'game': game, 'selected': 'a2', 'square': 'a3'})
        self.assertEqual(response.status_code, 400)
        self.assertIn('Шах! Защитите короля', response.json()['message'])

    def test_player_card_api_contract(self):
        app = FastAPI()
        app.include_router(player_router)
        operation = app.openapi()['paths']['/player']['get']
        self.assertEqual(operation['operationId'], 'player_card')
        self.assertIn('432', operation['responses'])
        self.assertTrue(any(p['name'] == 'user_id' and p['required'] for p in operation['parameters']))


if __name__ == '__main__':
    unittest.main()
