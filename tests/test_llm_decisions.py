import json
import unittest
from unittest.mock import patch

import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.endpoints.llm import llm_router
from app.logic.llm import LLMClient
from tests.test_llm_quota import FakeRedis
from app.redis.llm_quota import LLMQuotaStore


class DecisionTests(unittest.IsolatedAsyncioTestCase):
    async def test_decision_model_is_forwarded_to_apinex(self):
        for model in ('jev-1.13', 'free/jev-1.13', 'drex-v2.0'):
            with self.subTest(model=model):
                def handle(request):
                    self.assertEqual(request.url.path, '/v1/decisions')
                    self.assertEqual(json.loads(request.content)['model'], model)
                    return httpx.Response(200, json={'answers': {'topic': {'choice': 'other'}}})

                client = LLMClient(api_key='test', base_url='https://example.test/v1', provider='apinex')
                client._client = httpx.AsyncClient(base_url=client.base_url + '/', transport=httpx.MockTransport(handle))
                async with client:
                    result = await client.decide('text', {'topic': {'type': 'choice', 'instructions': 'Topic?',
                                                       'criteria': {'other': 'Other'}}}, model=model)
                self.assertEqual(result['answers']['topic']['choice'], 'other')

    def test_api_uses_selected_model_and_shared_quota(self):
        app = FastAPI()
        app.include_router(llm_router)
        quota = LLMQuotaStore(FakeRedis())
        async def decide(client, state, questions, *, model):
            return {'answers': {'result': {'choice': model}}}
        with patch('app.logic.llm_operations.store.llm_quota', quota), \
             patch('config.settings.ADMIN_USER_IDS', []), \
             patch.object(LLMClient, 'decide', decide), TestClient(app) as client:
            payload = {'model': 'drex-v2.0', 'state': 'text', 'questions': {'result': {'type': 'noul', 'instructions': 'OK?'}}}
            response = client.post('/llm/decisions', headers={'user_id': '42'}, json=payload)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()['content']['answers']['result']['choice'], 'drex-v2.0')
            self.assertEqual(client.get('/llm/limit', headers={'user_id': '42'}).json()['used'], 1)
