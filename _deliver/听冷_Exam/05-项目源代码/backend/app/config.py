import os

from pydantic_settings import BaseSettings

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Settings(BaseSettings):
    APP_NAME: str = "视觉回归测试平台"
    SQLITE_DB_PATH: str = os.path.join(BASE_DIR, "app_run.db")
    STORAGE_DIR: str = os.path.join(BASE_DIR, "storage")
    JWT_SECRET: str = "vrt-platform-secret-change-me"
    JWT_EXPIRE_MINUTES: int = 12 * 60
    HOST: str = "0.0.0.0"
    PORT: int = 8002

    class Config:
        env_file = ".env"


settings = Settings()
os.makedirs(settings.STORAGE_DIR, exist_ok=True)
