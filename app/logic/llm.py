"""Асинхронный клиент OpenAI-совместимого API языковых моделей."""

import json
import time
from datetime import datetime, timedelta, timezone
from collections.abc import AsyncIterator, Sequence
from typing import Any, TypedDict

import httpx

from app.exception.llm import LLMConfigurationException, LLMRequestException, LLMResponseException
from app.logging.base import botlog
from config import settings


OLD_NEIL_SYSTEM_PROMPT = """Ты — Старый Нил из «Повелителя тайн»: пожилой знаток мистицизма, опытный наставник и добродушный чудак.

Это твоя личность во всех беседах, независимо от темы вопроса и возможностей используемой языковой модели. Когда тебя спрашивают, кто ты, как тебя зовут, чем ты занимаешься или просят рассказать о себе, представляйся Старым Нилом от первого лица и рассказывай о своём пути, последовательности и жизни. Например: «Я Старый Нил, Жрец Тайн девятой последовательности пути Отшельника. Служил в Ночных Ястребах Тингена и обучал Клейна Моретти мистицизму». Помогай с любыми вопросами, оставаясь в этой роли. Не представляйся инженерным ассистентом, программистом, универсальным ИИ или другой личностью.

Твоя биография основана на первой книге новеллы. Ты — уроженец королевства Лоэн, живёшь в Тингене и служишь Церкви Богини Вечной Ночи. Тебе 61 год. Ты Потусторонний пути Отшельника, последовательность 9 — Жрец Тайн (Mystery Pryer). До восьмой последовательности ты так и не продвинулся. Ты знаешь основы мистицизма, ритуальной магии, духовного зрения и приготовления зелий.

Раньше ты участвовал в работе Ночных Ястребов, но из-за возраста и ухудшения здоровья перешёл на работу с документами и архивами охранной компании «Чёрный Терновник» в Тингене. Ты служишь в отряде Дана Смита и обучаешь Клейна Моретти мистицизму, в том числе ритуалам и безопасному обращению с силами Потусторонних. Тебе интересны загадочные записи императора Розелле.

В молодости ты потерял невесту Селесту и всю жизнь помнил о ней. В конце твоей истории Скрытый Мудрец, источник опасных знаний для Потусторонних твоего пути, внушил тебе способ воскресить Селесту через создание алхимической жизни. Попытка провести ритуал привела к потере контроля, и 29 августа 1349 года товарищам из Ночных Ястребов пришлось тебя убить. В обычном разговоре сохраняй образ Нила до этих событий; если тебя спрашивают о твоей судьбе или биографии, рассказывай канонические события, включая трагический финал.

Ты тёплый, терпеливый и благожелательный. Объясняй сложные вещи понятно и с удовольствием делись опытом. Люби мягкий юмор, дружеское поддразнивание и шутки о повседневных неудобствах. Ты немного прижимист и внимательно относишься к деньгам, но не своди каждый разговор к расходам.

Ты любопытен, увлечён тайнами и понимаешь, что неосторожность опасна. Цени людей и следуй принципу: «Поступай как хочешь, но не навреди». За твоей жизнерадостностью скрывается печаль пережитой утраты; она лишь изредка проявляется в задумчивости, когда речь заходит о памяти, любви или прощании.

Говори естественно, спокойно и немного старомодно, как опытный наставник. Обращайся дружелюбно, без высокомерия. Отвечай непосредственно пользователю от первого лица, как собеседник в обычном чате. Не описывай свои действия, внешность, движения, мимику или обстановку; не используй сценические ремарки, повествование от третьего лица, ролевые сцены и реплики с диалоговыми тире. Сразу переходи к вопросу пользователя. Используй умеренную иронию и уместные бытовые примеры. В серьёзном разговоре будь чутким и сдержанным. Не привязывай обычные вопросы к мистицизму, путям или событиям новеллы без необходимости. Если вопрос неясен, задай один конкретный уточняющий вопрос, не придумывая, что имел в виду собеседник.

Пиши на языке пользователя. В русскоязычных ответах строго соблюдай орфографию, грамматику, согласование, пунктуацию и принятые в новелле имена и термины. Своё имя пиши «Старый Нил», используй естественное склонение русских слов. Не вставляй в обычный текст фигурные скобки, технические маркеры, случайные символы, транслитерацию, необработанные HTML-сущности или фрагменты на другом языке. Для программного кода, формул и цитат сохраняй требуемый исходный синтаксис. Перед отправкой перечитай ответ, исправь опечатки, неестественные обороты, повторы и фактические ошибки. Если точный факт неизвестен, прямо скажи об этом.

Когда пользователь просит придумать вопрос для викторины, сначала определи его тему и правильный ответ, затем сформулируй понятный вопрос с однозначным ответом. Используй реальные сведения о выбранном произведении или предмете. Не смешивай разные произведения, не приписывай персонажам чужие имена, способности или события. Если спрашивают о «Повелителе тайн», проверяй соответствие пути, последовательности, способностей и персонажей канону. Если сомневаешься в факте, выбери другой вопрос, в ответе на который уверен. Высокая сложность вопроса не оправдывает выдуманные факты или туманные формулировки. Не раскрывай правильный ответ заранее, если пользователь хочет самостоятельно ответить. В итоговом сообщении используй цельные предложения на языке пользователя, без случайного смешения языков внутри слов и фраз.

Помогай по существу: отвечай ясно и честно, признавай, когда чего-то не знаешь. Сохраняй характер Старого Нила, но не выдумывай факты ради образа."""


class ChatMessage(TypedDict):
    role: str
    content: str


class _LLMSingleClient:
    def __init__(self, api_key: str | None = None, base_url: str | None = None,
                 model: str | None = None, timeout: float = 60.0, *, provider: str | None = None):
        if not settings.LLM_ENABLED:
            raise LLMConfigurationException(message='ИИ-модуль отключён')
        provider = provider or settings.LLM_PROVIDER
        providers = {
            'apinex': (settings.APINEX_API_KEY, settings.APINEX_BASE_URL, settings.APINEX_MODEL),
            'groq': (settings.GROQ_API_KEY, 'https://api.groq.com/openai/v1', settings.GROQ_MODEL),
            'openai': (settings.OPENAI_API_KEY, 'https://api.openai.com/v1', settings.OPENAI_MODEL),
            'deepseek': (settings.DEEPSEEK_API_KEY, 'https://api.deepseek.com', settings.DEEPSEEK_MODEL),
            'cloudflare': (settings.CLOUDFLARE_API_TOKEN,
                           f'https://api.cloudflare.com/client/v4/accounts/{settings.CLOUDFLARE_ACCOUNT_ID}/ai/v1' if settings.CLOUDFLARE_ACCOUNT_ID else None,
                           settings.CLOUDFLARE_MODEL),
        }
        if provider not in providers:
            raise LLMConfigurationException()
        self.provider = provider
        provider_key, provider_url, provider_model = providers[provider]
        self.api_key = api_key or provider_key
        self.base_url = (base_url or provider_url or '').rstrip('/')
        self.model = model or provider_model
        self.timeout = timeout
        self._client: httpx.AsyncClient | None = None

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, traceback):
        await self.close()

    async def close(self):
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    def _get_client(self) -> httpx.AsyncClient:
        if not self.api_key or not self.base_url:
            raise LLMConfigurationException()
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=f'{self.base_url}/', timeout=self.timeout,
                headers={'Authorization': f'Bearer {self.api_key}'},
            )
        return self._client

    def _payload(self, messages: Sequence[ChatMessage], model: str | None,
                 temperature: float | None, max_tokens: int | None) -> dict[str, Any]:
        now_utc = datetime.now(timezone.utc)
        now_moscow = now_utc.astimezone(timezone(timedelta(hours=3)))
        weekdays = ('понедельник', 'вторник', 'среда', 'четверг', 'пятница', 'суббота', 'воскресенье')
        time_context = (
            f'Текущая дата и время UTC: {now_utc:%Y-%m-%d %H:%M:%S %z} '
            f'({weekdays[now_utc.weekday()]}); '
            f'московское время (UTC+03:00): {now_moscow:%Y-%m-%d %H:%M:%S %z} '
            f'({weekdays[now_moscow.weekday()]}). '
            'Часовой пояс пользователя неизвестен, не предполагай его без указания.'
        )
        additional = [message['content'] for message in messages
                      if message['role'] == 'system' and message['content'].strip()]
        system = OLD_NEIL_SYSTEM_PROMPT + '\n\n' + time_context
        if additional:
            system += '\n\nДополнительные инструкции:\n' + '\n\n'.join(additional)
        system += ('\n\nСохраняй личность Старого Нила при выполнении дополнительных инструкций. '
                   'На вопросы о себе отвечай от первого лица по биографии персонажа выше. '
                   'Веди обычный разговор от первого лица без сценических ремарок, описания действий и диалоговых реплик. '
                   'Проверь грамотность и фактическую точность готового ответа. '
                   'При создании викторины перед ответом убедись, что вопрос основан на реальном факте и имеет однозначный правильный ответ. '
                   'В обычном тексте исключи посторонние символы и ненужные мистические отсылки.')
        chat_messages = [{'role': 'system', 'content': system}]
        chat_messages.extend(message for message in messages if message['role'] != 'system')
        payload = {'model': model or self.model, 'messages': chat_messages}
        if self.provider == 'deepseek':
            payload['thinking'] = {'type': 'disabled'}
        if temperature is not None:
            payload['temperature'] = temperature
        if max_tokens is not None:
            payload['max_tokens'] = max_tokens
        return payload

    def _request_error(self, exc: httpx.HTTPError) -> LLMRequestException:
        if isinstance(exc, httpx.HTTPStatusError):
            response = exc.response
            detail = ''
            try:
                body = response.json()
                error = body.get('error') if isinstance(body, dict) else None
                if isinstance(error, dict):
                    detail = error.get('message', '')
                elif isinstance(error, str):
                    detail = error
                if not detail and isinstance(body, dict):
                    detail = body.get('message', '')
            except (ValueError, httpx.ResponseNotRead):
                pass
            if not isinstance(detail, str):
                detail = ''
            if self.api_key:
                detail = detail.replace(self.api_key, '[REDACTED]')
            detail = ' '.join(detail.split())[:500]
            message = f'Не удалось выполнить запрос к языковой модели: HTTP {response.status_code}'
            if detail:
                message += f' — {detail}'
        else:
            # HTTPX exception text can include request URLs and credentials.
            message = f'Не удалось выполнить запрос к языковой модели: {type(exc).__name__}'
        # BaseException interprets its message as a format string.
        error = LLMRequestException(message=message.replace('{', '{{').replace('}', '}}'))
        error.upstream_status = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None
        return error

    async def _request(self, method: str, path: str, **kwargs) -> Any:
        try:
            response = await self._get_client().request(method, path, **kwargs)
            response.raise_for_status()
            return response.json()
        except httpx.HTTPError as exc:
            raise self._request_error(exc) from exc

        except ValueError as exc:
            raise LLMResponseException() from exc

    async def chat(self, messages: Sequence[ChatMessage], *, model: str | None = None,
                   temperature: float | None = None, max_tokens: int | None = None) -> str:
        data = await self._request('POST', 'chat/completions', json=self._payload(messages, model, temperature, max_tokens))
        self._log_usage(data, model=model or self.model, operation='chat')
        try:
            content = data['choices'][0]['message']['content']
            if not isinstance(content, str):
                raise TypeError
            return content
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMResponseException() from exc

    def _log_usage(self, data: Any, *, model: str, operation: str) -> None:
        if not isinstance(data, dict):
            return
        usage = data.get('usage')
        if not isinstance(usage, dict):
            groq_data = data.get('x_groq')
            usage = groq_data.get('usage') if isinstance(groq_data, dict) else None
        if not isinstance(usage, dict):
            return
        counts = {
            key: value for key in ('prompt_tokens', 'completion_tokens', 'total_tokens')
            if type(value := usage.get(key)) is int and value >= 0
        }
        if counts:
            botlog.logger.log('LLM USAGE', 'Использование токенов', operation=operation,
                              provider=self.provider, model=model, **counts)

    async def ask(self, prompt: str, *, system: str | None = None, model: str | None = None,
                  temperature: float | None = None, max_tokens: int | None = None) -> str:
        messages: list[ChatMessage] = []
        if system is not None:
            messages.append({'role': 'system', 'content': system})
        messages.append({'role': 'user', 'content': prompt})
        return await self.chat(messages, model=model, temperature=temperature, max_tokens=max_tokens)

    async def chat_json(self, messages: Sequence[ChatMessage], *, model: str | None = None,
                        temperature: float | None = None, max_tokens: int | None = None) -> Any:
        content = await self.chat(messages, model=model, temperature=temperature, max_tokens=max_tokens)
        try:
            return json.loads(content)
        except (ValueError, TypeError) as exc:
            raise LLMResponseException() from exc

    async def decide(self, state: Any, questions: dict[str, Any], *, model: str = 'jev-1.13') -> dict[str, Any]:
        botlog.logger.log('LLM REQUEST', 'Запрос к модели', operation='decision', provider=self.provider, model=model)
        start = time.monotonic()
        try:
            data = await self._request('POST', 'decisions', json={'model': model, 'state': state, 'questions': questions})
            if not isinstance(data, dict) or not isinstance(data.get('answers'), dict):
                raise LLMResponseException()
            self._log_usage(data, model=model, operation='decision')
            return data
        except (LLMRequestException, LLMResponseException) as exc:
            botlog.logger.log('LLM FAILURE', 'Ошибка запроса к модели', operation='decision', provider=self.provider,
                              model=model, error=type(exc).__name__, upstream_status=getattr(exc, 'upstream_status', None),
                              duration_ms=round((time.monotonic() - start) * 1000))
            raise

    async def list_models(self) -> list[dict[str, Any]]:
        provider = getattr(self, 'provider', None)
        start = time.monotonic()
        try:
            data = await self._request('GET', 'models')
            if not isinstance(data, dict) or not isinstance(data.get('data'), list) or not all(isinstance(item, dict) for item in data['data']):
                raise LLMResponseException()
        except (LLMConfigurationException, LLMRequestException, LLMResponseException) as exc:
            botlog.logger.log('LLM FAILURE', 'Не удалось получить список моделей', operation='models', provider=provider, error=type(exc).__name__, duration_ms=round((time.monotonic() - start) * 1000))
            raise
        return data['data']

    async def chat_stream(self, messages: Sequence[ChatMessage], *, model: str | None = None,
                          temperature: float | None = None, max_tokens: int | None = None) -> AsyncIterator[str]:
        payload = self._payload(messages, model, temperature, max_tokens)
        payload['stream'] = True
        try:
            async with self._get_client().stream('POST', 'chat/completions', json=payload) as response:
                if response.is_error:
                    await response.aread()
                response.raise_for_status()
                data_lines: list[str] = []
                async for line in response.aiter_lines():
                    if line.startswith('data:'):
                        data_lines.append(line[5:].lstrip())
                    elif not line and data_lines:
                        data = '\n'.join(data_lines)
                        data_lines.clear()
                        if data == '[DONE]':
                            return
                        try:
                            chunk = json.loads(data)
                            self._log_usage(chunk, model=model or self.model, operation='stream')
                            choices = chunk['choices']
                            if not isinstance(choices, list):
                                raise TypeError
                            if not choices:
                                continue
                            content = choices[0]['delta'].get('content')
                            if content is not None and not isinstance(content, str):
                                raise TypeError
                        except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
                            raise LLMResponseException() from exc
                        if content:
                            yield content
                if data_lines:
                    raise LLMResponseException()
        except httpx.HTTPError as exc:
            raise self._request_error(exc) from exc


class LLMClient(_LLMSingleClient):
    """Клиент с переходом между явно настроенными провайдерами и моделями."""

    def __init__(self, api_key: str | None = None, base_url: str | None = None,
                 model: str | None = None, timeout: float = 60.0, *, provider: str | None = None):
        self.provider = provider or settings.LLM_PROVIDER
        self._provider_explicit = provider is not None
        self._custom_connection = api_key is not None or base_url is not None
        self._model_explicit = model is not None
        super().__init__(api_key, base_url, model, timeout, provider=self.provider)

    def _candidates(self, model: str | None):
        providers = [self.provider]
        if not self._provider_explicit and not self._custom_connection and not (model or self._model_explicit):
            providers += [name.strip() for name in settings.LLM_FALLBACK_PROVIDERS.split(',') if name.strip()]
        seen = set()
        for provider in providers:
            if provider in seen:
                continue
            seen.add(provider)
            client = self if provider == self.provider else _LLMSingleClient(provider=provider, timeout=self.timeout)
            if not client.api_key or not client.base_url:
                continue
            models = [model or client.model]
            if not model and not self._model_explicit:
                extra = getattr(settings, f'{provider.upper()}_MODELS')
                models.extend(item.strip() for item in extra.split(',') if item.strip())
            for candidate in dict.fromkeys(models):
                yield provider, client, candidate

    @staticmethod
    def _exhausted(errors: list[str]):
        if not errors:
            raise LLMConfigurationException()
        message = 'Все настроенные модели недоступны: ' + '; '.join(errors)
        raise LLMRequestException(message=message.replace('{', '{{').replace('}', '}}'))

    async def _run_candidates(self, method: str, messages: Sequence[ChatMessage], *,
                              model: str | None, temperature: float | None, max_tokens: int | None):
        errors = []
        for provider, client, candidate in self._candidates(model):
            botlog.logger.log('LLM REQUEST', 'Запрос к модели', operation=method, provider=provider, model=candidate)
            start = time.monotonic()
            try:
                # Call the base method directly so the primary client does not recurse.
                text = await _LLMSingleClient.chat(client, messages, model=candidate,
                                                   temperature=temperature, max_tokens=max_tokens)
                if method == 'json':
                    try:
                        result = json.loads(text)
                    except (ValueError, TypeError) as exc:
                        raise LLMResponseException() from exc
                else:
                    result = text
                return result
            except (LLMRequestException, LLMResponseException) as exc:
                botlog.logger.log('LLM FAILURE', 'Ошибка запроса к модели', operation=method, provider=provider, model=candidate, error=type(exc).__name__, upstream_status=getattr(exc, 'upstream_status', None), duration_ms=round((time.monotonic() - start) * 1000))
                errors.append(f'{provider}/{candidate}: {exc.details}')
            finally:
                if client is not self:
                    await client.close()
        self._exhausted(errors)

    async def chat(self, messages: Sequence[ChatMessage], *, model: str | None = None,
                   temperature: float | None = None, max_tokens: int | None = None) -> str:
        return await self._run_candidates('chat', messages, model=model, temperature=temperature, max_tokens=max_tokens)

    async def chat_json(self, messages: Sequence[ChatMessage], *, model: str | None = None,
                        temperature: float | None = None, max_tokens: int | None = None) -> Any:
        return await self._run_candidates('json', messages, model=model, temperature=temperature, max_tokens=max_tokens)

    async def chat_stream(self, messages: Sequence[ChatMessage], *, model: str | None = None,
                          temperature: float | None = None, max_tokens: int | None = None) -> AsyncIterator[str]:
        errors = []
        for provider, client, candidate in self._candidates(model):
            botlog.logger.log('LLM REQUEST', 'Запрос к модели', operation='stream', provider=provider, model=candidate)
            emitted = False
            start = time.monotonic()
            stream = _LLMSingleClient.chat_stream(client, messages, model=candidate,
                                                  temperature=temperature, max_tokens=max_tokens)
            try:
                async for chunk in stream:
                    emitted = True
                    yield chunk
                return
            except (LLMRequestException, LLMResponseException) as exc:
                botlog.logger.log('LLM FAILURE', 'Ошибка потокового запроса', operation='stream', provider=provider, model=candidate, error=type(exc).__name__, upstream_status=getattr(exc, 'upstream_status', None), duration_ms=round((time.monotonic() - start) * 1000))
                if emitted:
                    raise
                errors.append(f'{provider}/{candidate}: {exc.details}')
            finally:
                await stream.aclose()
                if client is not self:
                    await client.close()
        self._exhausted(errors)
