import asyncio
import json
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.api.endpoints.llm import llm_router
from app.validate.api.item import QueryItemUse

from app.api.depends.session import run_transaction_callbacks
from app.exception.llm import LLMDailyLimitException, LLMResponseException
from app.logic.item import ItemLogic
from app.redis.llm_quota import LLMQuotaStore, current_window
from app.service.llm import LLMService
from app.validate.api.llm import QueryLLMAsk, QueryLLMChat, LLMMessage


class FakeRedis:
    def __init__(self):
        self.values = {}
        self.lock = asyncio.Lock()

    async def mget(self, *keys):
        async with self.lock:
            return [self.values.get(key) for key in keys]

    async def eval(self, script, count, *args):
        async with self.lock:
            if script == LLMQuotaStore.RESERVE:
                used, bonus, token, limit, _ = args
                if self.values.get(used, 0) >= limit + self.values.get(bonus, 0): return 0
                self.values[used] = self.values.get(used, 0) + 1
                self.values[token] = 1
                return 1
            if script == LLMQuotaStore.RELEASE:
                used, token = args
                if token not in self.values: return 0
                del self.values[token]
                self.values[used] = max(0, self.values.get(used, 0) - 1)
                return 1
            if script == LLMQuotaStore.BONUS:
                key, amount, _ = args
                self.values[key] = self.values.get(key, 0) + amount
                return self.values[key]
            if script == LLMQuotaStore.REVERSE_BONUS:
                key, amount = args
                self.values[key] = max(0, self.values.get(key, 0) - amount)
                return 1
            raise AssertionError('unexpected script')


class FakeClient:
    answer = 'ok'
    error = None
    calls = 0
    def __init__(self, **kwargs): pass
    async def __aenter__(self): return self
    async def __aexit__(self, *args): pass
    async def ask(self, *args, **kwargs):
        FakeClient.calls += 1
        if FakeClient.error: raise FakeClient.error
        return FakeClient.answer
    async def chat(self, *args, **kwargs): return await self.ask()
    async def chat_json(self, *args, **kwargs): return {'ok': True}
    async def chat_stream(self, *args, **kwargs):
        yield 'часть'
        if FakeClient.error: raise FakeClient.error
        yield 'ответ'


class LLMQuotaTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.redis = FakeRedis()
        self.quota = LLMQuotaStore(self.redis)
        FakeClient.answer, FakeClient.error, FakeClient.calls = 'ok', None, 0
        self.store_patch = patch('app.logic.llm_operations.store.llm_quota', self.quota)
        self.client_patch = patch('app.logic.llm_operations.LLMClient', FakeClient)
        self.admin_patch = patch('config.settings.ADMIN_USER_IDS', [1])
        self.store_patch.start(); self.client_patch.start(); self.admin_patch.start()
        self.addCleanup(self.store_patch.stop); self.addCleanup(self.client_patch.stop); self.addCleanup(self.admin_patch.stop)

    async def test_three_shared_answers_bonus_and_concurrency(self):
        reservations = await asyncio.gather(*(self.quota.reserve(42) for _ in range(20)))
        self.assertEqual(sum(r is not None for r in reservations), 3)
        self.assertIsNone(await self.quota.reserve(42))
        await self.quota.grant_bonus(42, 1)
        self.assertIsNotNone(await self.quota.reserve(42))
        self.assertIsNone(await self.quota.reserve(42))
        self.assertIsNotNone(await self.quota.reserve(43))

    async def test_moscow_midnight_and_rollback(self):
        before = datetime(2026, 12, 31, 20, 59, tzinfo=timezone.utc)
        after = datetime(2026, 12, 31, 21, 0, tzinfo=timezone.utc)
        self.assertEqual(current_window(before), ('20261231', int(after.timestamp())))
        self.assertEqual(current_window(after)[0], '20270101')
        token = await self.quota.reserve(42, now=before)
        await self.quota.release(token); await self.quota.release(token)
        self.assertEqual(self.redis.values[token.count_key], 0)
        key = await self.quota.grant_bonus(42, 3, now=before)
        await self.quota.reverse_bonus(key, 3)
        self.assertEqual(self.redis.values[key], 0)

    async def test_api_methods_share_limit_admin_bypass(self):
        svc = LLMService(42)
        ask = QueryLLMAsk(prompt='x')
        chat = QueryLLMChat(messages=[LLMMessage(role='user', content='x')])
        await svc.ask(ask); await svc.chat(chat); await svc.chat_json(chat)
        with self.assertRaises(LLMDailyLimitException):
            _ = [x async for x in svc.stream(chat)]
        await self.quota.grant_bonus(42, 1)
        self.assertEqual([x async for x in svc.stream(chat)], ['часть', 'ответ'])
        with self.assertRaises(LLMDailyLimitException): await svc.ask(ask)
        for _ in range(7): await LLMService(1).ask(ask)

    async def test_failure_empty_and_disconnected_stream_refund(self):
        svc = LLMService(42)
        FakeClient.error = RuntimeError('failed')
        with self.assertRaises(RuntimeError): await svc.ask(QueryLLMAsk(prompt='x'))
        FakeClient.error = None; FakeClient.answer = ''
        with self.assertRaises(LLMResponseException): await svc.ask(QueryLLMAsk(prompt='x'))
        stream = svc.stream(QueryLLMChat(messages=[LLMMessage(role='user', content='x')]))
        self.assertEqual(await anext(stream), 'часть'); await stream.aclose()
        self.assertEqual(sum(v for k,v in self.redis.values.items() if k.endswith(':used')), 0)

    async def test_item_grants_bonus_and_registers_rollback(self):
        logic = ItemLogic(AsyncSession(), user_id=42)
        session = SimpleNamespace(info={})
        logic.dao = SimpleNamespace(session=session)
        logic._consume_self = AsyncMock(return_value='result')
        logic.store = SimpleNamespace(llm_quota=self.quota)
        self.assertEqual(await logic._restore_llm_limit(object(), 2, 3), 'result')
        bonus_key = next(k for k in self.redis.values if k.endswith(':bonus'))
        self.assertEqual(self.redis.values[bonus_key], 3)
        await run_transaction_callbacks(session, 'after_rollback')
        self.assertEqual(self.redis.values[bonus_key], 0)

    async def test_item_action_dispatches_to_llm_handler(self):
        logic = ItemLogic(AsyncSession(), user_id=42)
        logic.dao = SimpleNamespace(item_sketch=SimpleNamespace(query_by_id=AsyncMock(
            return_value=SimpleNamespace(parameters={}, actions={'restore_llm_limit': {'arguments': {}}}))))
        logic._restore_llm_limit = AsyncMock(return_value='ok')
        self.assertEqual(await logic.use(QueryItemUse(item_id=1, stack_id=2, quantity=3)), 'ok')
        logic._restore_llm_limit.assert_awaited_once()
        self.assertEqual(logic._restore_llm_limit.await_args.args[1:], (2, 3))

    def test_llm_api_requires_user_and_reports_limit(self):
        app = FastAPI()
        app.include_router(llm_router)
        schema = app.openapi()
        self.assertIn('421', schema['paths']['/llm/ask']['post']['responses'])
        with TestClient(app) as client:
            self.assertEqual(client.post('/llm/ask', json={'prompt': 'x'}).status_code, 422)
            for _ in range(3):
                self.assertEqual(client.post('/llm/ask', headers={'user_id': '42'}, json={'prompt': 'x'}).status_code, 200)
            self.assertEqual(client.post('/llm/ask', headers={'user_id': '42'}, json={'prompt': 'x'}).status_code, 421)
            self.assertEqual(client.post('/llm/ask', headers={'user_id': '1'}, json={'prompt': 'x'}).status_code, 200)

    async def test_limit_with_bonus_and_midnight(self):
        before = datetime(2026, 12, 31, 20, 59, tzinfo=timezone.utc)
        after = datetime(2026, 12, 31, 21, 0, tzinfo=timezone.utc)
        self.assertEqual(await self.quota.get_limit(42, now=before), (0, 0, 60))
        await self.quota.reserve(42, now=before)
        await self.quota.grant_bonus(42, 2, now=before)
        self.assertEqual(await self.quota.get_limit(42, now=before), (1, 2, 60))
        self.assertEqual(await self.quota.get_limit(42, now=after), (0, 0, 86400))

    def test_limit_endpoint(self):
        app = FastAPI()
        app.include_router(llm_router)
        with TestClient(app) as client:
            self.assertEqual(client.get('/llm/limit').status_code, 422)
            headers = {'user_id': '42'}
            result = client.get('/llm/limit', headers=headers).json()
            self.assertEqual((result['used'], result['limit'], result['remaining'], result['unlimited']), (0, 3, 3, False))
            self.assertGreater(result['ttl'], 0)
            client.post('/llm/ask', headers=headers, json={'prompt': 'x'})
            result = client.get('/llm/limit', headers=headers).json()
            self.assertEqual((result['used'], result['remaining']), (1, 2))
            self.assertEqual(client.get('/llm/limit', headers={'user_id': '1'}).json(),
                             {'used': None, 'limit': None, 'remaining': None, 'ttl': None, 'unlimited': True})

    def test_shop_offer_cost(self):
        path = Path(__file__).parents[1] / 'app/logic/shop_catalog/metadata.json'
        offer = json.loads(path.read_text(encoding='utf-8'))['offers']['llm_ticket']
        self.assertEqual(offer['item'], 'llm_ticket')
        self.assertEqual(offer['prices']['chaos_coin'], {'chaos_coin': 1})


if __name__ == '__main__': unittest.main()
