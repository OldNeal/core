import asyncio

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.db.metods.ping import ping_db
from app.redis.base import redis_ping


health_router = APIRouter(prefix='/health', tags=['health'])


class PingResponse(BaseModel):
    ping_ms: int = Field(ge=0, description='Время ответа в миллисекундах')


async def check_ping(ping):
    try:
        result = await asyncio.wait_for(ping(), timeout=5)
        if result is None:
            raise ValueError('Empty ping response')
        return PingResponse(ping_ms=int(result))
    except Exception:
        raise HTTPException(status_code=503, detail='Сервис недоступен') from None


@health_router.get('/postgres', response_model=PingResponse, responses={503: {'description': 'PostgreSQL недоступен'}})
async def ping_postgres():
    return await check_ping(ping_db)


@health_router.get('/redis', response_model=PingResponse, responses={503: {'description': 'Redis недоступен'}})
async def ping_redis():
    return await check_ping(redis_ping)
