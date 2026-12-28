import asyncio
from unittest.mock import AsyncMock

import pytest

from config import settings
from app.exception.llm import LLMConfigurationException
from app.logic.llm import LLMClient
from app.logic.llm_operations import LLMLogic
from app.redis.store import store


def test_disabled_client_rejects_direct_use(monkeypatch):
    monkeypatch.setattr(settings, 'LLM_ENABLED', False)
    with pytest.raises(LLMConfigurationException, match='ИИ-модуль отключён'):
        LLMClient(api_key='test', base_url='https://example.test')


def test_disabled_requests_do_not_touch_quota(monkeypatch):
    monkeypatch.setattr(settings, 'LLM_ENABLED', False)
    reserve = AsyncMock()
    get_limit = AsyncMock()
    monkeypatch.setattr(store.llm_quota, 'reserve', reserve)
    monkeypatch.setattr(store.llm_quota, 'get_limit', get_limit)
    logic = LLMLogic(user_id=123)

    async def check():
        with pytest.raises(LLMConfigurationException):
            async with logic.quota():
                pytest.fail('disabled module entered quota')
        with pytest.raises(LLMConfigurationException):
            await logic.get_limit()
        with pytest.raises(LLMConfigurationException):
            await anext(logic.stream(None))

    asyncio.run(check())
    reserve.assert_not_called()
    get_limit.assert_not_called()
