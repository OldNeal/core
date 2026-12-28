from dark_swag import FastAPI
from fastapi import Depends, HTTPException
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from app.exception.base import BaseException
from config import settings, use_route_names_as_operation_ids
from app.redis.base import lifespan
from app.redis.store import store
import uvicorn, asyncio
from app.api.endpoints.main import base_router
from app.api.endpoints.health import health_router
from app.api.depends.chat import get_chat_settings
from app.api.midlwares import LogMidlware
from app.exception import BaseExceptionResponse, get_exception_codes
from app.validate.api.account_link import CreateAccountLink
from app.validate.api.base import AnswerMain
from app.validate.api.promocode import QueryPromoCodeSettings
from app.logging.base import botlog
from app.db.metods.ping import ping_db
from scripts.count_activity_points import main as scripts_count_activity_points

class CoreAPI(FastAPI):
    def openapi(self):
        if self.openapi_schema is not None:
            return self.openapi_schema
        schema = super().openapi()
        # Clientele 2.3.0 needs explicit null defaults when no fields are required.
        components = schema['components']['schemas']
        for model in (CreateAccountLink, QueryPromoCodeSettings):
            properties = components[model.__name__]['properties']
            for name, field in model.model_fields.items():
                if field.default is None:
                    properties[name]['default'] = None
        for path in schema['paths'].values():
            for method in ('get', 'put', 'post', 'delete', 'options', 'head', 'patch', 'trace'):
                if method in path:
                    operation = path[method]
                    operation.pop('description', None)
                    if operation.get('operationId') in {'stats_leaderboard', 'stats_sequence_beyonders'}:
                        # The request validation handler returns the documented 400 response.
                        operation['responses'].pop('422', None)
        return schema


app = CoreAPI(
    title=settings.TITLE,
    version=settings.VERSION,
    description=settings.DESCRIPTION,
    dependencies=[Depends(get_chat_settings)],
    responses=get_exception_codes(types=['base']),
    docs_url=settings.docs_url,
    redoc_url=settings.redoc_url,
    openapi_url=settings.openapi_url,
    lifespan=lifespan
)

app.include_router(base_router)
app.include_router(health_router)
app.add_middleware(LogMidlware)

@app.get('/', response_model=AnswerMain)
def main_endpoint():
    return AnswerMain(message=f'The Old Neal Core, version: {app.version}', version=app.version)

@app.exception_handler(BaseException)
async def handle_base_error(request, exc: BaseException):
    return JSONResponse(status_code=exc.status_code, content=exc.content)

@app.exception_handler(HTTPException)
async def handle_value_error(request, exc: HTTPException):
    response = BaseExceptionResponse(message=exc.detail, status_code=exc.status_code, headers=exc.headers)
    return JSONResponse(status_code=exc.status_code, content=response.model_dump())

@app.exception_handler(RequestValidationError)
async def handle_errors(request, exc):
    formatted_errors = [
        {
            "field": " -> ".join(str(loc) for loc in err["loc"]),
            "message": err["msg"],
            "type": err["type"]
        }
        for err in exc.errors()
    ]
    response = BaseExceptionResponse(message="⚠️ Ошибка валидации входных данных в запросе", status_code=400, content=formatted_errors)

    return JSONResponse(status_code=response.status_code, content=response.model_dump())

@app.exception_handler(Exception)
async def handle_any_error(request, exc):
    botlog.logger.error(exc)
    response = BaseExceptionResponse(message='Unknown exception', status_code=500, headers={}, kwargs={'exc':str(exc)})
    return JSONResponse(status_code=response.status_code, content=response.model_dump())

use_route_names_as_operation_ids(app)

async def main():
    try:
        botlog.logger.info('Core запускается')
        await ping_db(True)
        await store.start()
        botlog.start()
        uvicorn.run(
            settings.APP,
            host=settings.HOST,
            port=settings.PORT,
            reload=settings.is_reload,
            log_level=settings.UVICORN_LOG_LEVEL,
            access_log=settings.is_access_log
            )
    except Exception as e:
        botlog.logger.critical(str(e))
    finally:
        botlog.stop()

if __name__ == '__main__':
    asyncio.run(main())
