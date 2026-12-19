import json

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.api.depends.user import UserId
from app.exception import get_exception_codes
from app.exception.llm import LLMException
from app.service.llm import LLMService
from app.validate.api.llm import AnswerLLMChat, AnswerLLMJson, AnswerLLMLimit, AnswerLLMModels, LLMProvider, QueryLLMAsk, QueryLLMChat, QueryLLMDecision


llm_router = APIRouter(prefix='/llm', tags=['llm'], responses=get_exception_codes(types=['llm']))


@llm_router.get('/limit', response_model=AnswerLLMLimit)
async def llm_limit(user_id: UserId) -> AnswerLLMLimit:
    return await LLMService(user_id).get_limit()


@llm_router.post('/ask', response_model=AnswerLLMChat)
async def llm_ask(query: QueryLLMAsk, user_id: UserId) -> AnswerLLMChat:
    return await LLMService(user_id).ask(query)


@llm_router.post('/decisions', response_model=AnswerLLMJson)
async def llm_decisions(query: QueryLLMDecision, user_id: UserId) -> AnswerLLMJson:
    return await LLMService(user_id).decide(query)


@llm_router.post('/chat', response_model=AnswerLLMChat)
async def llm_chat(query: QueryLLMChat, user_id: UserId) -> AnswerLLMChat:
    return await LLMService(user_id).chat(query)


@llm_router.post('/chat/json', response_model=AnswerLLMJson)
async def llm_chat_json(query: QueryLLMChat, user_id: UserId) -> AnswerLLMJson:
    return await LLMService(user_id).chat_json(query)


@llm_router.post('/chat/stream', response_class=StreamingResponse, responses={200: {'description': 'SSE: события content, error и done', 'content': {'text/event-stream': {}}}})
async def llm_chat_stream(query: QueryLLMChat, user_id: UserId) -> StreamingResponse:
    stream = LLMService(user_id).stream(query)
    try:
        first = await anext(stream, None)
    except BaseException:
        await stream.aclose()
        raise

    async def events():
        try:
            if first is not None:
                yield f'event: content\ndata: {json.dumps({"content": first}, ensure_ascii=False)}\n\n'
            async for chunk in stream:
                yield f'event: content\ndata: {json.dumps({"content": chunk}, ensure_ascii=False)}\n\n'
            yield 'event: done\ndata: {}\n\n'
        except LLMException as exc:
            yield f'event: error\ndata: {json.dumps(exc.content, ensure_ascii=False)}\n\n'
        finally:
            await stream.aclose()

    return StreamingResponse(events(), media_type='text/event-stream')


@llm_router.get('/models', response_model=AnswerLLMModels)
async def llm_models(provider: LLMProvider | None = None) -> AnswerLLMModels:
    return await LLMService().models(provider)
