from fastapi import Request
from json import JSONDecodeError
from pydantic import ValidationError
from starlette.middleware.base import BaseHTTPMiddleware
from app.validate.api.base import QueryBody
from app.logging.base import botlog
import uuid

class LogMidlware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        request_id = request.headers.get('request_id', uuid.uuid4().hex)
        platform = request.headers.get('platform')
        context = {'platform':platform, 'client_ip':request.client.host, 'request_id':request_id}
        if chat_id := request.headers.get('chat_id'):
            context['chat_id'] = chat_id
        try:
            payload = await request.json()
            body = QueryBody.model_validate(payload)
            context = {'user_id':body.user_id} | context | {'is_admin':body.is_admin}
            telegram = payload.get('telegram')
            tg_id = telegram.get('tg_id') if isinstance(telegram, dict) else None
            if tg_id is not None:
                context |= {'tg_id':tg_id}
        except (JSONDecodeError, UnicodeDecodeError, ValidationError):
            pass
        with botlog.logger.contextualize(**context):
            with botlog.logger.catch(reraise=True):
                response = await call_next(request)
                resolved_chat_id = getattr(request.state, 'chat_id', None)
                query_context = {'chat_id': resolved_chat_id} if resolved_chat_id is not None else {}
                botlog.query(request.url, request.method, status_code=response.status_code, **query_context)
                return response
