from dotenv import load_dotenv
import os
from pathlib import Path
from fastapi.routing import APIRoute

# Загружаем .env из корня проекта
load_dotenv(Path(__file__).parent / '.env.server')

class Settings:
    STARTUP_SCRIPTS = os.getenv('STARTUP_SCRIPTS', '')
    STARTUP_SCRIPT_ARGS = os.getenv('STARTUP_SCRIPT_ARGS', '{}')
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

    APINEX_API_KEY = os.getenv('APINEX_API_KEY') or os.getenv('LLM_API_KEY')
    APINEX_BASE_URL = os.getenv('APINEX_BASE_URL') or os.getenv('LLM_BASE_URL') or 'https://api.apinex.bond/v1'
    APINEX_MODEL = os.getenv('APINEX_MODEL') or os.getenv('LLM_MODEL') or 'free/glm-5.3-flash'
    QUESTION_JEV_MODEL = os.getenv('QUESTION_JEV_MODEL', 'jev-1.13')
    LLM_ASK_MODEL = os.getenv('LLM_ASK_MODEL') or None
    LLM_CHAT_MODEL = os.getenv('LLM_CHAT_MODEL') or None
    LLM_JSON_MODEL = os.getenv('LLM_JSON_MODEL') or None
    LLM_STREAM_MODEL = os.getenv('LLM_STREAM_MODEL') or None
    LLM_SIMILAR_MODEL = os.getenv('LLM_SIMILAR_MODEL') or None
    LLM_DECISION_MODEL = os.getenv('LLM_DECISION_MODEL') or 'jev-1.13'
    LLM_ENABLED = os.getenv('LLM_ENABLED', 'true').strip().lower() in {'t', 'true', '1'}
    LLM_PROVIDER = os.getenv('LLM_PROVIDER', 'apinex').strip().lower()
    GROQ_API_KEY = os.getenv('GROQ_API_KEY')
    OPENAI_API_KEY = os.getenv('OPENAI_API_KEY')
    DEEPSEEK_API_KEY = os.getenv('DEEPSEEK_API_KEY')
    CLOUDFLARE_API_TOKEN = os.getenv('CLOUDFLARE_API_TOKEN')
    CLOUDFLARE_ACCOUNT_ID = os.getenv('CLOUDFLARE_ACCOUNT_ID')
    GROQ_MODEL = os.getenv('GROQ_MODEL', 'openai/gpt-oss-120b')
    OPENAI_MODEL = os.getenv('OPENAI_MODEL', 'gpt-4o-mini')
    DEEPSEEK_MODEL = os.getenv('DEEPSEEK_MODEL', 'deepseek-flash')
    CLOUDFLARE_MODEL = os.getenv('CLOUDFLARE_MODEL', '@cf/meta/llama-3.1-8b-instruct')
    LLM_FALLBACK_PROVIDERS = os.getenv('LLM_FALLBACK_PROVIDERS', 'apinex,groq,openai,cloudflare,deepseek')
    APINEX_MODELS = os.getenv('APINEX_MODELS', '')
    GROQ_MODELS = os.getenv('GROQ_MODELS', '')
    OPENAI_MODELS = os.getenv('OPENAI_MODELS', '')
    DEEPSEEK_MODELS = os.getenv('DEEPSEEK_MODELS', '')
    CLOUDFLARE_MODELS = os.getenv('CLOUDFLARE_MODELS', '')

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
