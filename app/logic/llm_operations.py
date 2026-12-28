from contextlib import asynccontextmanager

from config import settings
from app.exception.llm import LLMDailyLimitException, LLMConfigurationException, LLMResponseException
from app.logic.llm import LLMClient
from app.redis.store import store
from app.redis.llm_quota import DAILY_LLM_LIMIT
from app.validate.api.llm import AnswerLLMChat, AnswerLLMJson, AnswerLLMLimit, AnswerLLMModels, QueryLLMAsk, QueryLLMChat, QueryLLMDecision


class LLMLogic:
    def __init__(self, user_id: int | None = None):
        self.user_id = user_id

    async def get_limit(self) -> AnswerLLMLimit:
        if not settings.LLM_ENABLED:
            raise LLMConfigurationException(message='ИИ-модуль отключён')
        if self.user_id is None:
            raise ValueError('user_id is required for LLM requests')
        if self.user_id in settings.admins:
            return AnswerLLMLimit(used=None, limit=None, remaining=None, ttl=None, unlimited=True)
        used, bonus, ttl = await store.llm_quota.get_limit(self.user_id)
        limit = DAILY_LLM_LIMIT + bonus
        return AnswerLLMLimit(used=used, limit=limit, remaining=max(0, limit - used), ttl=ttl, unlimited=False)

    @asynccontextmanager
    async def quota(self):
        if not settings.LLM_ENABLED:
            raise LLMConfigurationException(message='ИИ-модуль отключён')
        if self.user_id is None:
            raise ValueError('user_id is required for LLM requests')
        reservation = None
        if self.user_id not in settings.admins:
            reservation = await store.llm_quota.reserve(self.user_id)
            if reservation is None:
                raise LLMDailyLimitException()
        try:
            yield
        except BaseException:
            if reservation is not None:
                await store.llm_quota.release(reservation)
            raise

    async def ask(self, query: QueryLLMAsk) -> AnswerLLMChat:
        async with self.quota():
            async with LLMClient(provider=query.provider) as client:
                content = await client.ask(
                    query.prompt, system=query.system, model=query.model or settings.LLM_ASK_MODEL,
                    temperature=query.temperature, max_tokens=query.max_tokens,
                )
            if not content.strip():
                raise LLMResponseException()
            return AnswerLLMChat(content=content)

    async def stream(self, query: QueryLLMChat):
        async with self.quota():
            async with LLMClient(provider=query.provider) as client:
                stream = client.chat_stream(
                    [message.model_dump() for message in query.messages],
                    model=query.model or settings.LLM_STREAM_MODEL, temperature=query.temperature, max_tokens=query.max_tokens,
                )
                emitted = False
                try:
                    async for chunk in stream:
                        emitted = True
                        yield chunk
                finally:
                    await stream.aclose()
                if not emitted:
                    raise LLMResponseException()

    async def chat(self, query: QueryLLMChat) -> AnswerLLMChat:
        async with self.quota():
            async with LLMClient(provider=query.provider) as client:
                content = await client.chat(
                    [message.model_dump() for message in query.messages],
                    model=query.model or settings.LLM_CHAT_MODEL, temperature=query.temperature, max_tokens=query.max_tokens,
                )
            if not content.strip():
                raise LLMResponseException()
            return AnswerLLMChat(content=content)

    async def chat_json(self, query: QueryLLMChat) -> AnswerLLMJson:
        async with self.quota():
            async with LLMClient(provider=query.provider) as client:
                content = await client.chat_json(
                    [message.model_dump() for message in query.messages],
                    model=query.model or settings.LLM_JSON_MODEL, temperature=query.temperature, max_tokens=query.max_tokens,
                )
            return AnswerLLMJson(content=content)

    async def decide(self, query: QueryLLMDecision) -> AnswerLLMJson:
        async with self.quota():
            async with LLMClient(provider='apinex') as client:
                content = await client.decide(query.state, query.questions, model=query.model or settings.LLM_DECISION_MODEL)
            return AnswerLLMJson(content=content)

    async def models(self, provider: str | None = None) -> AnswerLLMModels:
        async with LLMClient(provider=provider) as client:
            return AnswerLLMModels(models=await client.list_models())
