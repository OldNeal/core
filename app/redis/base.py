from config import settings
import asyncio
from contextlib import asynccontextmanager, suppress
from redis.asyncio import Redis
from dark_swag import FastAPI
from datetime import datetime
from app.logging.base import botlog
from app.exception.base import RedisError
from app.startup_scripts import run_startup_scripts

redis_client = Redis(
    host=settings.REDIS_HOST,
    port=settings.REDIS_PORT,
    password=settings.REDIS_PASSWORD,
    decode_responses=True
)

async def redis_ping(logged: bool = False):
            try:
                start = datetime.now()
                response = await redis_client.ping()
                if response:
                    end = datetime.now()
                    result = f'{int((end - start).total_seconds()*1000)}'
                    if logged:
                        botlog.logger.info('Redis работает', ping=result)
                    return result
            except Exception as e:
                raise RedisError(error=str(e))

@asynccontextmanager
async def lifespan(app: FastAPI):
    task = None
    try:
        await run_startup_scripts()
        if app is not None:
            from app.service.beyonder_madness import catch_up_madness, restore_madness_effects, run_madness

            await restore_madness_effects()
            await catch_up_madness()
            task = asyncio.create_task(run_madness())
        yield
    finally:
        if task is not None:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
        await redis_client.aclose()

class BaseHashs:
    LIMIT_NOTIFIED = 'message:limit-notified:{counter_key}'

    @classmethod
    def limit_notified(cls, counter_key: str) -> str:
        return cls.LIMIT_NOTIFIED.format(counter_key=counter_key)

    @staticmethod
    def discord_field(internal_id: int) -> str:
        return f'discord:{internal_id}'

class BaseStore:
    hashs_cls = BaseHashs
    hashs: type[BaseHashs]

    def __init__(self, client: Redis, **kwargs):
        self.client = client
        self.kwargs = kwargs

        self.hashs = self.hashs_cls
