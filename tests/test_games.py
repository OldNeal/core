import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db.base import Base
from app.db.models.game import GameSessionDB, GameSnapshotDB
from run import app


class GameApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        engine = create_async_engine('sqlite+aiosqlite://')
        self.addAsyncCleanup(engine.dispose)
        async with engine.begin() as conn:
            await conn.run_sync(
                Base.metadata.create_all,
                tables=[GameSessionDB.__table__, GameSnapshotDB.__table__],
            )
        self.sessions = async_sessionmaker(engine, expire_on_commit=False)
        self.enterContext(patch('app.api.depends.session.async_session_maker', self.sessions))
        self.client = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url='http://test/games/',
        ))
        self.initial = {'chat_id': -1001234567890, 'game': 'amon', 'state': {'status': 'waiting'}}

    async def test_sessions_and_history(self):
        created = await self.client.post('sessions', json=self.initial)
        self.assertEqual(created.status_code, 200, created.text)
        game = created.json()
        self.assertEqual(game, self.initial | {'id': game['id'], 'thread_id': 0, 'version': 1})
        path = f"sessions/{game['id']}"
        self.assertEqual((await self.client.post('sessions', json=self.initial)).status_code, 409)
        other = await self.client.post('sessions', json=self.initial | {'thread_id': 9})
        self.assertEqual(other.status_code, 200)
        state = {'status': 'running', 'players': [{'id': 42, 'name': 'Амон'}]}
        updated = await self.client.put(path, json={'version': 1, 'state': state})
        self.assertEqual(updated.json(), game | {'version': 2, 'state': state})
        self.assertEqual((await self.client.put(path, json={'version': 1, 'state': {}})).status_code, 409)
        finished = {'status': 'finished'}
        result = await self.client.put(path, json={'version': 2, 'state': finished})
        self.assertEqual(result.status_code, 200)
        self.assertEqual((await self.client.get(path)).json(), result.json())
        self.assertEqual((await self.client.get('sessions')).json(), [other.json()])
        self.assertEqual((await self.client.post('sessions', json=self.initial)).status_code, 200)
        self.assertEqual((await self.client.put(path, json={'version': 3, 'state': state})).status_code, 409)
        self.assertEqual((await self.client.get('sessions/999')).status_code, 404)
        async with self.sessions() as session:
            query = (
                select(GameSnapshotDB.version, GameSnapshotDB.state)
                .where(GameSnapshotDB.session_id == game['id'])
                .order_by(GameSnapshotDB.version)
            )
            history = (await session.execute(query)).all()
        self.assertEqual(history, [(1, self.initial['state']), (2, state), (3, finished)])

    async def test_active_sessions_across_pages(self):
        for thread_id in range(3):
            created = await self.client.post('sessions', json=self.initial | {'thread_id': thread_id})
            self.assertEqual(created.status_code, 200)
        first = (await self.client.get('sessions', params={'per_page': 1})).json()
        self.assertEqual([row['thread_id'] for row in first], [0])
        finished = await self.client.put(
            f"sessions/{first[0]['id']}", json={'version': 1, 'state': {'status': 'finished'}},
        )
        self.assertEqual(finished.status_code, 200)
        remaining = await self.client.get('sessions', params={'after_id': first[0]['id']})
        self.assertEqual([row['thread_id'] for row in remaining.json()], [1, 2])
        for size in (0, 101):
            response = await self.client.get('sessions', params={'per_page': size})
            self.assertEqual(response.status_code, 400)

    async def test_mafia_config_inherited_only_within_chat(self):
        initial = self.initial | {
            'game': 'mafia',
            'state': {
                'status': 'lobby', 'phase_started': 100, 'deadline': 280,
                'config': {'night_seconds': 120, 'lobby_seconds': 180},
            },
        }
        first = (await self.client.post('sessions', json=initial)).json()
        state = {'status': 'finished', 'config': {'night_seconds': 65, 'lobby_seconds': 90}, 'players': {'42': {}}}
        await self.client.put(f"sessions/{first['id']}", json={'version': 1, 'state': state})
        for invalid in (None, '100', True):
            bad_state = initial['state'] | {'phase_started': invalid}
            response = await self.client.post('sessions', json=initial | {'state': bad_state})
            self.assertEqual(response.status_code, 400)
            self.assertIn('phase_started', response.text)
        next_game = await self.client.post('sessions', json=initial | {'thread_id': 9})
        self.assertEqual(next_game.json()['state'], {
            'status': 'lobby', 'phase_started': 100, 'deadline': 190,
            'config': {'night_seconds': 65, 'lobby_seconds': 90},
        })
        other = await self.client.post('sessions', json=initial | {'chat_id': -7})
        self.assertEqual(other.json()['state'], initial['state'])

    async def test_bunker_inherits_only_bunker_settings(self):
        initial = self.initial | {
            'game': 'bunker',
            'state': {'status': 'lobby', 'phase_started': 100, 'config': {'lobby_seconds': 180}},
        }
        first = (await self.client.post('sessions', json=initial)).json()
        state = {'status': 'finished', 'config': {'lobby_seconds': 60, 'secret_vote': True}}
        await self.client.put(f"sessions/{first['id']}", json={'version': 1, 'state': state})
        mafia = await self.client.post('sessions', json=initial | {'game': 'mafia'})
        self.assertEqual(mafia.json()['state'], initial['state'])
        bunker = await self.client.post('sessions', json=initial | {'thread_id': 2})
        self.assertEqual(bunker.json()['state']['config'], state['config'])
        self.assertEqual(bunker.json()['state']['deadline'], 160)

    async def test_spy_inherits_settings_without_reusing_secrets(self):
        initial = self.initial | {
            'game': 'spy',
            'state': {'status': 'lobby', 'phase_started': 100, 'config': {'lobby_seconds': 180}},
        }
        first = (await self.client.post('sessions', json=initial)).json()
        state = {'status': 'finished', 'config': {'lobby_seconds': 75, 'allow_guess': False},
                 'spy': 42, 'location': 'Архив'}
        await self.client.put(f"sessions/{first['id']}", json={'version': 1, 'state': state})
        other = await self.client.post('sessions', json=initial | {'game': 'bunker'})
        self.assertEqual(other.json()['state'], initial['state'])
        next_game = await self.client.post('sessions', json=initial | {'thread_id': 2})
        self.assertEqual(next_game.json()['state'], initial['state'] | {'config': state['config'], 'deadline': 175})

    async def test_word_games_in_adjacent_topics_and_inherited_rules(self):
        initial = self.initial | {'game': 'crocodile', 'state': {'status': 'lobby', 'config': {'score_limit': 5}}}
        first = (await self.client.post('sessions', json=initial)).json()
        other = initial | {'game': 'whoami'}
        self.assertEqual((await self.client.post('sessions', json=other)).status_code, 409)
        second = (await self.client.post('sessions', json=other | {'thread_id': 9})).json()
        for row, limit in ((first, 8), (second, 3)):
            state = {'status': 'finished', 'config': {'score_limit': limit}, 'word': 'secret'}
            await self.client.put(f"sessions/{row['id']}", json={'version': 1, 'state': state})
            next_game = await self.client.post('sessions', json=initial | {'game': row['game'], 'thread_id': row['thread_id']})
            self.assertEqual(next_game.json()['state'], {'status': 'lobby', 'config': state['config']})

    async def test_snapshot_failure_rolls_back_session(self):
        with patch('app.db.dao.game.GameDAO.save_snapshot', side_effect=RuntimeError('snapshot')):
            with self.assertRaises(RuntimeError):
                await self.client.post('sessions', json=self.initial)
        self.assertEqual((await self.client.get('sessions')).json(), [])

    async def test_account(self):
        with patch('app.db.dao.user.UserDAO.query_by_tg_id', new_callable=AsyncMock) as lookup:
            lookup.return_value = None
            self.assertEqual((await self.client.get('account/42')).status_code, 404)
            lookup.return_value = SimpleNamespace(id=8, is_ban=True)
            self.assertEqual((await self.client.get('account/42')).status_code, 403)
            lookup.return_value.is_ban = False
            self.assertEqual((await self.client.get('account/42')).json(), {'id': 8})
            lookup.assert_awaited_with(42)


class GameHeartbeatTests(unittest.IsolatedAsyncioTestCase):
    async def test_shared_heartbeat(self):
        with (
            patch('app.redis.game.time', return_value=123),
            patch('app.redis.store.store.game.client.set', new_callable=AsyncMock, side_effect=[None, '100']) as write,
        ):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url='http://test',
            ) as client:
                first = await client.post('/games/heartbeat', json={'instance': 'one'})
                second = await client.post('/games/heartbeat', json={'instance': 'two'})
        self.assertEqual(first.json(), {'previous': None})
        self.assertEqual(second.json(), {'previous': 100})
        write.assert_awaited_with('games:heartbeat', 123, get=True)
