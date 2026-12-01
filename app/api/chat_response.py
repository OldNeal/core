from functools import wraps
from inspect import Parameter, signature

from fastapi.routing import APIRoute

from app.api.depends.chat import ChatId
from app.db.dao.models import ChatDAO
from app.validate.api.base import AnswerBody, AnswerChatBody


class ChatResponseRoute(APIRoute):
    def __init__(self, path, endpoint, *, response_model=None, **kwargs):
        if isinstance(response_model, type) and issubclass(response_model, AnswerBody):
            endpoint = self.with_chat_response(endpoint)
        super().__init__(path, endpoint, response_model=response_model, **kwargs)

    @staticmethod
    def with_chat_response(endpoint):
        endpoint_signature = signature(endpoint, eval_str=True)
        if 'response_chat_id' in endpoint_signature.parameters:
            return endpoint

        @wraps(endpoint)
        async def with_chat(*, response_chat_id: int | None, **kwargs):
            result = await endpoint(**kwargs)
            if response_chat_id is not None and isinstance(result, AnswerBody):
                chat = await ChatDAO(kwargs['session']).find_one_or_none_by_id(response_chat_id)
                if chat is not None:
                    result.chat = AnswerChatBody.from_chat(chat)
            return result

        # Let FastAPI resolve the header dependency without changing the endpoint's public inputs.
        with_chat.__signature__ = endpoint_signature.replace(parameters=[
            *endpoint_signature.parameters.values(),
            Parameter('response_chat_id', Parameter.KEYWORD_ONLY, annotation=ChatId),
        ])
        return with_chat
