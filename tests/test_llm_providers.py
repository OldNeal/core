import json
from datetime import datetime, timezone
from unittest.mock import patch

import httpx
import pytest

from app.logic.llm import LLMClient, OLD_NEIL_SYSTEM_PROMPT
from app.exception.llm import LLMConfigurationException, LLMRequestException
from config import settings


def test_default_persona_and_explicit_system_prompt():
    client = LLMClient(api_key='test-key', base_url='https://example.test/v1')
    messages = [{'role': 'user', 'content': 'Привет'}]
    result = client._payload(messages, None, None, None)['messages']
    assert result[0]['role'] == 'system'
    assert OLD_NEIL_SYSTEM_PROMPT in result[0]['content']
    assert 'Текущая дата и время UTC:' in result[0]['content']
    assert 'московское время (UTC+03:00):' in result[0]['content']
    assert result[1:] == messages
    assert messages == [{'role': 'user', 'content': 'Привет'}]

    custom = [{'role': 'system', 'content': 'Свой промпт'}, *messages]
    result = client._payload(custom, None, None, None)['messages']
    assert result[0]['role'] == 'system'
    assert OLD_NEIL_SYSTEM_PROMPT in result[0]['content']
    assert 'Свой промпт' in result[0]['content']
    assert result[1:] == messages
    assert custom[0]['content'] == 'Свой промпт'


def test_system_prompt_uses_core_clock_and_preserves_additional_instructions():
    client = LLMClient(api_key='test-key', base_url='https://example.test/v1')
    messages = [
        {'role': 'system', 'content': 'Свой промпт'},
        {'role': 'user', 'content': 'Привет'},
    ]
    with patch('app.logic.llm.datetime', wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 31, 23, 45, tzinfo=timezone.utc)
        result = client._payload(messages, None, None, None)['messages']
    assert len(result) == 2
    assert OLD_NEIL_SYSTEM_PROMPT in result[0]['content']
    assert 'Свой промпт' in result[0]['content']
    assert '2026-12-31 23:45:00 +0000 (четверг)' in result[0]['content']
    assert '2027-01-01 02:45:00 +0300 (пятница)' in result[0]['content']
    assert result[1] == messages[1]


@pytest.mark.asyncio
@pytest.mark.parametrize(('provider', 'key_name', 'host', 'model'), [
    ('apinex', 'APINEX_API_KEY', 'api.apinex.bond', 'free/glm-5.3-flash'),
    ('groq', 'GROQ_API_KEY', 'api.groq.com', 'openai/gpt-oss-120b'),
    ('openai', 'OPENAI_API_KEY', 'api.openai.com', 'gpt-4o-mini'),
    ('deepseek', 'DEEPSEEK_API_KEY', 'api.deepseek.com', 'deepseek-flash'),
    ('cloudflare', 'CLOUDFLARE_API_TOKEN', 'api.cloudflare.com', '@cf/meta/llama-3.1-8b-instruct'),
])
async def test_provider_sends_chat_to_configured_endpoint(monkeypatch, provider, key_name, host, model):
    monkeypatch.setattr(settings, key_name, 'test-key')
    monkeypatch.setattr(settings, 'CLOUDFLARE_ACCOUNT_ID', 'account')
    monkeypatch.setattr(settings, 'APINEX_BASE_URL', 'https://api.apinex.bond/v1')
    monkeypatch.setattr(settings, {'apinex': 'APINEX_MODEL', 'groq': 'GROQ_MODEL',
                                'openai': 'OPENAI_MODEL', 'cloudflare': 'CLOUDFLARE_MODEL',
                                'deepseek': 'DEEPSEEK_MODEL'}[provider], model)
    client = LLMClient(provider=provider)

    def handle(request):
        assert request.url.host == host
        assert request.headers['authorization'] == 'Bearer test-key'
        payload = json.loads(request.content)
        assert payload['model'] == model
        if provider == 'deepseek':
            assert payload['thinking'] == {'type': 'disabled'}
        else:
            assert 'thinking' not in payload
        return httpx.Response(200, json={'choices': [{'message': {'content': 'ok'}}]})

    client._client = httpx.AsyncClient(base_url=client.base_url + '/', transport=httpx.MockTransport(handle),
                                      headers={'Authorization': f'Bearer {client.api_key}'})
    async with client:
        assert await client.ask('hello') == 'ok'


def test_missing_cloudflare_account_and_unknown_provider(monkeypatch):
    monkeypatch.setattr(settings, 'CLOUDFLARE_ACCOUNT_ID', None)
    monkeypatch.setattr(settings, 'CLOUDFLARE_API_TOKEN', 'test-key')
    with pytest.raises(LLMConfigurationException):
        LLMClient(provider='cloudflare')._get_client()
    with pytest.raises(LLMConfigurationException):
        LLMClient(provider='unknown')


@pytest.mark.asyncio
@pytest.mark.parametrize('stream', [False, True])
async def test_provider_error_includes_status_and_redacts_key(stream):
    client = LLMClient(api_key='secret-key', base_url='https://example.test/v1')
    client._client = httpx.AsyncClient(
        base_url=client.base_url + '/',
        transport=httpx.MockTransport(lambda request: httpx.Response(
            429, json={'error': {'message': 'Quota exceeded for secret-key {model}'}}
        )),
    )
    async with client:
        with pytest.raises(LLMRequestException) as error:
            if stream:
                async for _ in client.chat_stream([{'role': 'user', 'content': 'hello'}]):
                    pass
            else:
                await client.ask('hello')
    assert 'HTTP 429' in error.value.content['message']
    assert 'Quota exceeded' in error.value.content['message']
    assert 'secret-key' not in str(error.value.content)


@pytest.mark.asyncio
async def test_network_error_includes_type():
    client = LLMClient(api_key='secret-key', base_url='https://example.test/v1')

    def fail(request):
        raise httpx.ConnectTimeout('secret-key', request=request)

    client._client = httpx.AsyncClient(base_url=client.base_url + '/', transport=httpx.MockTransport(fail))
    async with client:
        with pytest.raises(LLMRequestException) as error:
            await client.ask('hello')
    assert 'ConnectTimeout' in error.value.content['message']
    assert 'secret-key' not in str(error.value.content)


@pytest.mark.asyncio
@pytest.mark.parametrize('status', [400, 401, 403, 413, 422, 429, 500, None])
async def test_fallback_models_and_providers(monkeypatch, status):
    from app.logic.llm import _LLMSingleClient

    monkeypatch.setattr(settings, 'LLM_PROVIDER', 'apinex')
    monkeypatch.setattr(settings, 'LLM_FALLBACK_PROVIDERS', 'apinex,groq')
    monkeypatch.setattr(settings, 'APINEX_API_KEY', 'one')
    monkeypatch.setattr(settings, 'GROQ_API_KEY', 'two')
    monkeypatch.setattr(settings, 'APINEX_MODEL', 'first')
    monkeypatch.setattr(settings, 'APINEX_MODELS', 'second')
    monkeypatch.setattr(settings, 'GROQ_MODEL', 'third')
    attempts = []

    async def chat(self, messages, *, model, **kwargs):
        attempts.append(model)
        if model != 'third':
            error = LLMRequestException(message=f'HTTP {status}', to_print=False)
            error.upstream_status = status
            raise error
        return 'ok'

    monkeypatch.setattr(_LLMSingleClient, 'chat', chat)
    async with LLMClient() as client:
        assert await client.ask('hello') == 'ok'
    assert attempts == ['first', 'second', 'third']


@pytest.mark.asyncio
async def test_stream_does_not_retry_after_output(monkeypatch):
    from app.logic.llm import _LLMSingleClient

    monkeypatch.setattr(settings, 'APINEX_API_KEY', 'one')
    monkeypatch.setattr(settings, 'APINEX_MODELS', 'second')
    attempts = []

    async def stream(self, messages, *, model, **kwargs):
        attempts.append(model)
        yield 'partial'
        error = LLMRequestException(message='HTTP 429', to_print=False)
        error.upstream_status = 429
        raise error

    monkeypatch.setattr(_LLMSingleClient, 'chat_stream', stream)
    async with LLMClient(provider='apinex') as client:
        with pytest.raises(LLMRequestException):
            async for _ in client.chat_stream([{'role': 'user', 'content': 'hello'}]):
                pass
    assert len(attempts) == 1
