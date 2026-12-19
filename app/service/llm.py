from app.logic.llm_operations import LLMLogic
from app.validate.api.llm import QueryLLMAsk, QueryLLMChat, QueryLLMDecision


class LLMService:
    def __init__(self, user_id: int | None = None):
        self.logic = LLMLogic(user_id)

    async def get_limit(self):
        return await self.logic.get_limit()

    async def ask(self, query: QueryLLMAsk):
        return await self.logic.ask(query)

    async def decide(self, query: QueryLLMDecision):
        return await self.logic.decide(query)

    async def chat(self, query: QueryLLMChat):
        return await self.logic.chat(query)

    async def chat_json(self, query: QueryLLMChat):
        return await self.logic.chat_json(query)

    def stream(self, query: QueryLLMChat):
        return self.logic.stream(query)

    async def models(self, provider: str | None = None):
        return await self.logic.models(provider)
