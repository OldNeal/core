from typing import Any, Literal

from pydantic import Field

from app.validate.api.base import BaseAPIValidate

LLMProvider = Literal['apinex', 'groq', 'openai', 'cloudflare', 'deepseek']


class LLMMessage(BaseAPIValidate):
    role: Literal['system', 'user', 'assistant']
    content: str = Field(min_length=1)


class QueryLLMChat(BaseAPIValidate):
    provider: LLMProvider | None = None
    messages: list[LLMMessage] = Field(min_length=1)
    model: str | None = Field(default=None, min_length=1)
    temperature: float | None = Field(default=None, ge=0, le=2)
    max_tokens: int | None = Field(default=None, gt=0)


class QueryLLMAsk(BaseAPIValidate):
    provider: LLMProvider | None = None
    prompt: str = Field(min_length=1)
    system: str | None = None
    model: str | None = Field(default=None, min_length=1)
    temperature: float | None = Field(default=None, ge=0, le=2)
    max_tokens: int | None = Field(default=None, gt=0)


class QueryLLMDecision(BaseAPIValidate):
    model: str | None = Field(default=None, min_length=1)
    state: str | dict[str, Any] | list[Any]
    questions: dict[str, dict[str, Any]] = Field(min_length=1)


class AnswerLLMChat(BaseAPIValidate):
    content: str


class AnswerLLMJson(BaseAPIValidate):
    content: Any


class AnswerLLMModels(BaseAPIValidate):
    models: list[dict[str, Any]]


class AnswerLLMLimit(BaseAPIValidate):
    used: int | None
    limit: int | None
    remaining: int | None
    ttl: int | None
    unlimited: bool
