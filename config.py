from dotenv import load_dotenv
import os
from pathlib import Path
from fastapi.routing import APIRoute

# Загружаем .env из корня проекта
load_dotenv(Path(__file__).parent / '.env')

class Settings:
    DB_USER = os.getenv('DB_USER')
    DB_PASSWORD = os.getenv('DB_PASSWORD')
    DB_HOST = os.getenv('DB_HOST')
    DB_PORT = os.getenv('DB_PORT')
    DB_NAME = os.getenv('DB_NAME')

    TITLE = 'Old Neal Core'
    DESCRIPTION = 'Core для Старого Нила'
    VERSION = os.getenv('VERSION')
    DOCS = os.getenv('DOCS', 'f')

    APP = os.getenv('APP', 'run:app')
    HOST = os.getenv('HOST', '0.0.0.0')
    PORT = int(os.getenv('PORT', 8000))
    RELOAD = os.getenv('RELOAD', 'f')
    UVICORN_LOG_LEVEL = os.getenv('UVICORN_LOG_LEVEL', "WARNING")
    UVICORN_ACCESS_LOG = os.getenv('UVICORN_ACCESS_LOG', "f")

    ADMIN_USER_IDS = [int(id) for id in os.getenv('ADMIN_USER_IDS', '').split(',') if id]

    REDIS_HOST = os.getenv('REDIS_HOST', '127.0.0.1')
    REDIS_PORT = int(os.getenv('REDIS_PORT', 6379))
    REDIS_PASSWORD = os.getenv('REDIS_PASSWORD')

    TELEGRAM_NOTIFICATIONS_ENABLED = os.getenv('telegram_notifications_enabled', 'true').strip().lower() in {'t', 'true', '1'}
    TELEGRAM_NOTIFY_ACTIVITY_POINTS = os.getenv('telegram_notify_activity_points', 'true').strip().lower() in {'t', 'true', '1'}
    TELEGRAM_NOTIFY_LIMITS = os.getenv('telegram_notify_limits', 'true').strip().lower() in {'t', 'true', '1'}
    TELEGRAM_NOTIFY_ITEM_GIVE = os.getenv('telegram_notify_item_give', 'true').strip().lower() in {'t', 'true', '1'}
    TELEGRAM_NOTIFY_ITEM_TAKE = os.getenv('telegram_notify_item_take', 'true').strip().lower() in {'t', 'true', '1'}

    VALUES = {}
    TELEGRAM_NOTIFY_ITEM_TRANSFER = os.getenv('telegram_notify_item_transfer', 'true').strip().lower() in {'t', 'true', '1'}
    TELEGRAM_NOTIFY_ORGAN = os.getenv('telegram_notify_organ', 'true').strip().lower() in {'t', 'true', '1'}

    def get_db_url(self):
        return (f"postgresql+asyncpg://{self.DB_USER}:{self.DB_PASSWORD}@"
                f"{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}")

    @property
    def admins(self):
        return self.ADMIN_USER_IDS

    @property
    def is_reload(self):
        return True if self.RELOAD == 't' else False

    @property
    def is_access_log(self):
        return True if self.UVICORN_ACCESS_LOG == 't' else False

    @property
    def docs_url(self):
        return '/docs' if self.DOCS == 't' else None

    @property
    def redoc_url(self):
        return '/redoc' if self.DOCS == 't' else None

    @property
    def openapi_url(self):
        return '/openapi.json' if self.DOCS == 't' else None

    @property
    def activity_points_factor(self) -> int:
        return self.VALUES.get('activity_points_factor', 1)


settings = Settings()
admins = settings.admins

def use_route_names_as_operation_ids(app) -> None:
    for route in app.routes:
        if isinstance(route, APIRoute):
            route.operation_id = route.name

