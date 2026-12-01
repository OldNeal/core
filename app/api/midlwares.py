from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from app.logging.base import botlog
import uuid

class LogMidlware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        request_id = request.headers.get('request_id', uuid.uuid4().hex)
        platform = request.headers.get('platform')
        context = {'platform':platform, 'client_ip':request.client.host, 'request_id':request_id}
        if user_id := request.headers.get('user_id'):
            context['user_id'] = user_id
        if chat_id := request.headers.get('chat_id'):
            context['chat_id'] = chat_id
        if is_admin := request.headers.get('is_admin'):
            context['is_admin'] = is_admin
        with botlog.logger.contextualize(**context):
            with botlog.logger.catch(reraise=True):
                response = await call_next(request)
                resolved_chat_id = getattr(request.state, 'chat_id', None)
                query_context = {'chat_id': resolved_chat_id} if resolved_chat_id is not None else {}
                if (tg_id := getattr(request.state, 'tg_id', None)) is not None:
                    query_context['tg_id'] = tg_id
                botlog.query(request.url, request.method, status_code=response.status_code, **query_context)
                return response
