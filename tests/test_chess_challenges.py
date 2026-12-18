"""Checks the complete challenge lifecycle against a temporary database."""
import unittest
from importlib.util import find_spec

from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

import app.db.models.main  # Register ORM relationships.
from app.db.models.chess import ChessGameDB, ChessPlayerDB
from app.exception.chess import ChessChallengeError, ChessGameNotFoundError, ChessTurnError
from app.service.chess import StoredChessService
from app.service.player import PlayerService
from app.exception.base import UserDontFind


@unittest.skipUnless(find_spec('aiosqlite'), 'aiosqlite is required')
class ChessChallengesTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.engine = create_async_engine('sqlite+aiosqlite:///:memory:')
        async with self.engine.begin() as conn:
            await conn.execute(text('CREATE TABLE "UserDB" (id INTEGER PRIMARY KEY, name TEXT, tg_id BIGINT, setting JSON)'))
            await conn.execute(text('CREATE TABLE "TgUserDB" (id INTEGER PRIMARY KEY, tg_id BIGINT, fullname TEXT)'))
            await conn.execute(text('CREATE TABLE "DsUserDB" (id INTEGER PRIMARY KEY, user_id INTEGER, username TEXT, global_name TEXT)'))
            await conn.execute(text('CREATE TABLE "PlayerDB" (id INTEGER PRIMARY KEY, user_id BIGINT NOT NULL, created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL, updated_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL)'))
            await conn.execute(text('CREATE TABLE "EruditeDB" (id INTEGER PRIMARY KEY, player_id BIGINT, rating FLOAT, rating_deviation FLOAT, rating_volatility FLOAT, created_at DATETIME, updated_at DATETIME)'))
            await conn.run_sync(lambda c: ChessPlayerDB.__table__.create(c))
            await conn.run_sync(lambda c: ChessGameDB.__table__.create(c))
            await conn.execute(text('INSERT INTO "UserDB" (id) VALUES (1), (2), (3)'))
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)
        self.session = self.sessions()

    async def asyncTearDown(self):
        await self.session.close()
        await self.engine.dispose()

    async def test_challenge_game_and_history(self):
        white = StoredChessService(self.session, 1)
        black = StoredChessService(self.session, 2)
        stranger = StoredChessService(self.session, 3)
        with self.assertRaises(ChessChallengeError):
            await white.start(1)
        challenge = await white.start(2)
        game_id = challenge.game_id
        self.assertEqual(challenge.status, 'pending')
        with self.assertRaises(ChessGameNotFoundError):
            await stranger.action(game_id, 'accept')
        with self.assertRaises(ChessChallengeError):
            await white.action(game_id, 'accept')
        board = await black.action(game_id, 'accept')
        self.assertEqual(board.status, 'active')
        self.assertEqual((await black.action(game_id, 'accept')).status, 'active')
        with self.assertRaises(ChessTurnError):
            await black.select(game_id, 'e7')
        await white.select(game_id, 'e2')
        board = await white.select(game_id, 'e4')
        self.assertEqual(board.game.moves, ['e2e4'])
        with self.assertRaises(ChessTurnError):
            await white.select(game_id, 'd2')
        await black.select(game_id, 'e7')
        board = await black.select(game_id, 'e5')
        self.assertEqual(board.game.moves, ['e2e4', 'e7e5'])
        board = await black.action(game_id, 'resign')
        self.assertTrue(board.winner)
        self.assertEqual(board.result, 'resignation')
        await self.session.commit()
        self.assertEqual((await white.history(0, 10)).games[0].game_id, game_id)
        self.assertEqual((await black.history(0, 10)).games[0].game_id, game_id)
        self.assertEqual((await stranger.history(0, 10)).count, 0)
        entry = (await black.history(0, 10)).games[0]
        self.assertEqual((entry.owner_user_id, entry.opponent_user_id, entry.owner_is_white), (1, 2, True))
        card = await black.player_card()
        self.assertEqual(card.player.user_id, 2)
        self.assertEqual(card.statistics.games_finished, 1)
        self.assertEqual((await stranger.player_card()).statistics.games_started, 0)
        general_card = await PlayerService(self.session, user_id=2).card()
        self.assertEqual(general_card.user_id, 2)
        self.assertEqual(general_card.games.chess.games_finished, 1)
        self.assertIsNone(general_card.games.erudite)
        empty_card = await PlayerService(self.session, user_id=3).card()
        self.assertIsNone(empty_card.player_id)
        self.assertEqual(empty_card.games.chess.games_started, 0)
        await self.session.execute(text("INSERT INTO \"DsUserDB\" (id, user_id, username, global_name) VALUES (1, 3, 'discord', 'Display')"))
        self.session.expire_all()
        self.assertEqual((await PlayerService(self.session, user_id=3).card()).name, 'Display')
        with self.assertRaises(UserDontFind):
            await PlayerService(self.session, user_id=999).card()

    async def test_open_challenge_color_selection_and_pgn(self):
        owner = StoredChessService(self.session, 1)
        opponent = StoredChessService(self.session, 2)
        stranger = StoredChessService(self.session, 3)
        invitation = await owner.start(challenge=True)
        game_id = invitation.game_id
        token = invitation.invite_token
        self.assertIsNotNone(token)
        self.assertIsNone(invitation.opponent)
        await owner.choose_color(game_id, 'black')
        with self.assertRaises(ChessGameNotFoundError):
            await stranger.join(game_id, '0' * 16)
        lobby = await opponent.join(game_id, token)
        self.assertEqual(lobby.status, 'choosing')
        self.assertIsNone(lobby.invite_token)
        with self.assertRaises(ChessChallengeError):
            await stranger.join(game_id, token)
        with self.assertRaises(ChessChallengeError):
            await opponent.select(game_id, 'e2')

        board = await opponent.choose_color(game_id, 'random')
        self.assertEqual(board.status, 'active')
        self.assertFalse(board.owner_is_white)
        with self.assertRaises(ChessTurnError):
            await owner.select(game_id, 'e2')
        await opponent.select(game_id, 'e2')
        await opponent.select(game_id, 'e4')
        self.assertIn('1. e4 *', (await owner.pgn(game_id)).pgn)
        self.assertEqual((await owner.pgn(game_id)).pgn, (await opponent.pgn(game_id)).pgn)
        with self.assertRaises(ChessGameNotFoundError):
            await stranger.pgn(game_id)
        board = await owner.action(game_id, 'resign')
        self.assertTrue(board.winner)
        self.assertIn('[Result "1-0"]', board.pgn)
        self.assertIn('1. e4 1-0', board.pgn)
        self.assertEqual((await owner.pgn(game_id)).pgn, board.pgn)

    async def test_decline_and_cancel(self):
        white = StoredChessService(self.session, 1)
        black = StoredChessService(self.session, 2)
        game_id = (await white.start(2)).game_id
        with self.assertRaises(ChessChallengeError):
            await black.action(game_id, 'cancel')
        self.assertEqual((await black.action(game_id, 'decline')).status, 'declined')
        game_id = (await white.start(2)).game_id
        self.assertEqual((await white.action(game_id, 'cancel')).status, 'cancelled')


if __name__ == '__main__':
    unittest.main()
