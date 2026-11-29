from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://lemeau:lemeau@localhost:5432/lemeau"
    redis_url: str = "redis://localhost:6379/0"
    secret_enc_key: str = ""
    secret_enc_key_id: str = "k1"


settings = Settings()
